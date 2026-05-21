"""Organization management endpoints."""

import re
from datetime import datetime, timezone
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.api.deps import (
    CurrentUser,
    OrgAdmin,
    OrgOwner,
    OrgViewer,
)
from app.core.database import get_db
from app.models.document import Document
from app.models.organization import Organization, OrganizationMembership, OrgRole
from app.models.user import User
from app.schemas.common import PaginatedResponse, SuccessResponse
from app.schemas.organization import (
    CurrentUsageResponse,
    InvitationResponse,
    MemberInvite,
    MemberResponse,
    OrganizationCreate,
    OrganizationResponse,
    OrganizationWithRole,
    PlanInfo,
    PlanLimits,
    RoleUpdate,
    RoleUpdateResponse,
    OrganizationStats,
    UsageCosts,
    UsageDetails,
    UsageMetric,
    UsagePeriod,
)

router = APIRouter()


def generate_slug(name: str) -> str:
    """Generate URL-friendly slug."""
    slug = name.lower().strip()
    slug = re.sub(r"[^\w\s-]", "", slug)
    slug = re.sub(r"[\s_]+", "-", slug)
    slug = re.sub(r"-+", "-", slug)
    return slug[:100]


@router.post(
    "",
    response_model=SuccessResponse[OrganizationWithRole],
    status_code=status.HTTP_201_CREATED,
)
async def create_organization(
    data: OrganizationCreate,
    user: CurrentUser,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> SuccessResponse[OrganizationWithRole]:
    """Create a new organization.
    
    Current user becomes the owner.
    """
    # Generate or validate slug
    slug = data.slug or generate_slug(data.name)
    
    # Check slug uniqueness
    result = await db.execute(
        select(Organization).where(Organization.slug == slug)
    )
    if result.scalar_one_or_none():
        # Try adding a suffix
        base_slug = slug
        counter = 1
        while True:
            slug = f"{base_slug}-{counter}"
            result = await db.execute(
                select(Organization).where(Organization.slug == slug)
            )
            if not result.scalar_one_or_none():
                break
            counter += 1
    
    # Create organization
    org = Organization(
        name=data.name,
        slug=slug,
        created_by_user_id=user.id,
    )
    db.add(org)
    await db.flush()
    
    # Create membership (owner)
    membership = OrganizationMembership(
        org_id=org.id,
        user_id=user.id,
        role=OrgRole.OWNER,
        invitation_accepted_at=datetime.now(timezone.utc),
    )
    db.add(membership)
    await db.commit()
    
    return SuccessResponse(
        data=OrganizationWithRole(
            id=org.id,
            name=org.name,
            slug=org.slug,
            settings=org.settings,
            role=OrgRole.OWNER,
            created_at=org.created_at,
            updated_at=org.updated_at,
        )
    )


@router.get("", response_model=SuccessResponse[PaginatedResponse[OrganizationWithRole]])
async def list_organizations(
    user: CurrentUser,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> SuccessResponse[PaginatedResponse[OrganizationWithRole]]:
    """List organizations the current user belongs to."""
    result = await db.execute(
        select(OrganizationMembership)
        .options(selectinload(OrganizationMembership.organization))
        .where(OrganizationMembership.user_id == user.id)
    )
    memberships = result.scalars().all()
    
    items = []
    for m in memberships:
        if m.organization.deleted_at:
            continue
        
        # Get member and document counts
        member_count_result = await db.execute(
            select(func.count(OrganizationMembership.id))
            .where(OrganizationMembership.org_id == m.org_id)
        )
        member_count = member_count_result.scalar() or 0
        
        doc_count_result = await db.execute(
            select(func.count(Document.id))
            .where(Document.org_id == m.org_id)
            .where(Document.deleted_at.is_(None))
        )
        doc_count = doc_count_result.scalar() or 0
        
        items.append(OrganizationWithRole(
            id=m.organization.id,
            name=m.organization.name,
            slug=m.organization.slug,
            settings=m.organization.settings,
            role=m.role,
            member_count=member_count,
            document_count=doc_count,
            created_at=m.organization.created_at,
            updated_at=m.organization.updated_at,
        ))
    
    return SuccessResponse(
        data=PaginatedResponse(
            items=items,
            total=len(items),
            page=1,
            page_size=len(items),
        )
    )


@router.get(
    "/{org_id}/dashboard-stats",
    response_model=SuccessResponse[OrganizationStats],
)
async def get_organization_stats(
    org_id: UUID,
    membership: OrgViewer,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> SuccessResponse[OrganizationStats]:
    """Get organization dashboard statistics."""
    # Document count
    doc_count_result = await db.execute(
        select(func.count(Document.id))
        .where(Document.org_id == org_id)
        .where(Document.deleted_at.is_(None))
    )
    doc_count = doc_count_result.scalar() or 0
    
    # Storage used
    storage_result = await db.execute(
        select(func.sum(Document.size_bytes))
        .where(Document.org_id == org_id)
        .where(Document.deleted_at.is_(None))
    )
    storage_used = storage_result.scalar() or 0
    
    # Member count
    member_count_result = await db.execute(
        select(func.count(OrganizationMembership.id))
        .where(OrganizationMembership.org_id == org_id)
    )
    member_count = member_count_result.scalar() or 0
    
    # Recent documents (last 30 days)
    from datetime import timedelta
    thirty_days_ago = datetime.now(timezone.utc).replace(
        hour=0, minute=0, second=0, microsecond=0
    ) - timedelta(days=30)
    recent_result = await db.execute(
        select(func.count(Document.id))
        .where(Document.org_id == org_id)
        .where(Document.created_at >= thirty_days_ago)
        .where(Document.deleted_at.is_(None))
    )
    recent_count = recent_result.scalar() or 0
    
    return SuccessResponse(
        data=OrganizationStats(
            document_count=doc_count,
            storage_used_bytes=storage_used,
            member_count=member_count,
            recent_documents=recent_count,
        )
    )


@router.get("/{org_id}", response_model=SuccessResponse[OrganizationWithRole])
async def get_organization(
    org_id: UUID,
    membership: OrgViewer,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> SuccessResponse[OrganizationWithRole]:
    """Get organization details."""
    result = await db.execute(
        select(Organization).where(Organization.id == org_id)
    )
    org = result.scalar_one()
    
    # Get counts
    member_count_result = await db.execute(
        select(func.count(OrganizationMembership.id))
        .where(OrganizationMembership.org_id == org_id)
    )
    member_count = member_count_result.scalar() or 0
    
    doc_count_result = await db.execute(
        select(func.count(Document.id))
        .where(Document.org_id == org_id)
        .where(Document.deleted_at.is_(None))
    )
    doc_count = doc_count_result.scalar() or 0
    
    return SuccessResponse(
        data=OrganizationWithRole(
            id=org.id,
            name=org.name,
            slug=org.slug,
            settings=org.settings,
            role=membership.role,
            member_count=member_count,
            document_count=doc_count,
            created_at=org.created_at,
            updated_at=org.updated_at,
        )
    )


@router.get(
    "/{org_id}/members",
    response_model=SuccessResponse[PaginatedResponse[MemberResponse]],
)
async def list_members(
    org_id: UUID,
    membership: OrgViewer,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> SuccessResponse[PaginatedResponse[MemberResponse]]:
    """List organization members."""
    result = await db.execute(
        select(OrganizationMembership)
        .options(selectinload(OrganizationMembership.user))
        .where(OrganizationMembership.org_id == org_id)
        .order_by(OrganizationMembership.created_at)
    )
    memberships = result.scalars().all()
    
    items = []
    for m in memberships:
        # Get invited by user name if exists
        invited_by = None
        if m.invited_by_user_id:
            inviter_result = await db.execute(
                select(User.name).where(User.id == m.invited_by_user_id)
            )
            invited_by = inviter_result.scalar()
        
        items.append(MemberResponse(
            user_id=m.user.id,
            email=m.user.email,
            name=m.user.name,
            role=m.role,
            joined_at=m.invitation_accepted_at or m.created_at,
            invited_by=invited_by,
        ))
    
    return SuccessResponse(
        data=PaginatedResponse(
            items=items,
            total=len(items),
            page=1,
            page_size=len(items),
        )
    )


@router.post(
    "/{org_id}/members/invite",
    response_model=SuccessResponse[InvitationResponse],
    status_code=status.HTTP_201_CREATED,
)
async def invite_member(
    org_id: UUID,
    data: MemberInvite,
    user: CurrentUser,
    membership: OrgAdmin,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> SuccessResponse[InvitationResponse]:
    """Invite a new member to the organization."""
    # Check if user exists
    result = await db.execute(
        select(User).where(User.email == data.email.lower())
    )
    invited_user = result.scalar_one_or_none()
    
    if not invited_user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "NOT_FOUND", "message": "User not found. They must register first."},
        )
    
    # Check if already a member
    result = await db.execute(
        select(OrganizationMembership)
        .where(OrganizationMembership.org_id == org_id)
        .where(OrganizationMembership.user_id == invited_user.id)
    )
    if result.scalar_one_or_none():
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={"code": "CONFLICT", "message": "User is already a member"},
        )
    
    # Create membership
    new_membership = OrganizationMembership(
        org_id=org_id,
        user_id=invited_user.id,
        role=data.role,
        invited_by_user_id=user.id,
        invitation_accepted_at=datetime.now(timezone.utc),  # Auto-accept for now
    )
    db.add(new_membership)
    await db.commit()
    
    return SuccessResponse(
        data=InvitationResponse(
            invitation_id=new_membership.id,
            email=invited_user.email,
            role=data.role,
            invited_by=user.name or user.email,
            expires_at=datetime.now(timezone.utc),  # Not used for auto-accept
        )
    )


@router.patch(
    "/{org_id}/members/{user_id}/role",
    response_model=SuccessResponse[RoleUpdateResponse],
)
async def update_member_role(
    org_id: UUID,
    user_id: UUID,
    data: RoleUpdate,
    current_user: CurrentUser,
    membership: OrgOwner,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> SuccessResponse[RoleUpdateResponse]:
    """Update a member's role. Owner only."""
    # Cannot change own role
    if user_id == current_user.id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"code": "VALIDATION_ERROR", "message": "Cannot change your own role"},
        )
    
    # Find target membership
    result = await db.execute(
        select(OrganizationMembership)
        .where(OrganizationMembership.org_id == org_id)
        .where(OrganizationMembership.user_id == user_id)
    )
    target_membership = result.scalar_one_or_none()
    
    if not target_membership:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "NOT_FOUND", "message": "Member not found"},
        )
    
    # Update role
    target_membership.role = data.role
    target_membership.updated_at = datetime.now(timezone.utc)
    await db.commit()
    
    return SuccessResponse(
        data=RoleUpdateResponse(
            user_id=user_id,
            role=data.role,
            updated_at=target_membership.updated_at,
        )
    )


@router.delete("/{org_id}/members/{user_id}", status_code=status.HTTP_204_NO_CONTENT)
async def remove_member(
    org_id: UUID,
    user_id: UUID,
    current_user: CurrentUser,
    membership: OrgAdmin,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> None:
    """Remove a member from the organization."""
    # Find target membership
    result = await db.execute(
        select(OrganizationMembership)
        .where(OrganizationMembership.org_id == org_id)
        .where(OrganizationMembership.user_id == user_id)
    )
    target_membership = result.scalar_one_or_none()
    
    if not target_membership:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "NOT_FOUND", "message": "Member not found"},
        )
    
    # Cannot remove owner
    if target_membership.role == OrgRole.OWNER:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"code": "VALIDATION_ERROR", "message": "Cannot remove the owner"},
        )
    
    # Cannot remove self (use leave endpoint instead)
    if user_id == current_user.id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"code": "VALIDATION_ERROR", "message": "Use leave endpoint to remove yourself"},
        )
    
    await db.delete(target_membership)
    await db.commit()


@router.get(
    "/{org_id}/usage/current",
    response_model=SuccessResponse[CurrentUsageResponse],
)
async def get_current_usage(
    org_id: UUID,
    membership: OrgViewer,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> SuccessResponse[CurrentUsageResponse]:
    """Get current usage for the organization.
    
    Returns usage metrics for the current billing period,
    including plan limits and API costs.
    """
    from app.models.subscription import OrganizationSubscription, OrganizationUsage, Plan, PlanTier
    from app.models.logs import RAGLog
    from dateutil.relativedelta import relativedelta
    
    # Get subscription with plan
    sub_result = await db.execute(
        select(OrganizationSubscription)
        .options(selectinload(OrganizationSubscription.plan))
        .where(OrganizationSubscription.org_id == org_id)
    )
    subscription = sub_result.scalar_one_or_none()
    
    # Default to free tier if no subscription
    if subscription and subscription.plan:
        plan = subscription.plan
        plan_name = plan.name.value
        max_docs = plan.max_documents
        max_storage_gb = plan.max_storage_gb
        max_rag = plan.max_rag_queries_per_month
    else:
        plan_name = "free"
        max_docs = 10
        max_storage_gb = 1
        max_rag = 10
    
    # Current period (month)
    now = datetime.now(timezone.utc)
    period_start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    period_end = (period_start + relativedelta(months=1))
    
    # Get document count
    doc_count_result = await db.execute(
        select(func.count(Document.id))
        .where(Document.org_id == org_id)
        .where(Document.deleted_at.is_(None))
    )
    doc_count = doc_count_result.scalar() or 0
    
    # Get storage used
    storage_result = await db.execute(
        select(func.sum(Document.size_bytes))
        .where(Document.org_id == org_id)
        .where(Document.deleted_at.is_(None))
    )
    storage_bytes = storage_result.scalar() or 0
    storage_gb = storage_bytes / (1024 ** 3)
    
    # Get RAG query count for current period
    rag_count_result = await db.execute(
        select(func.count(RAGLog.id))
        .where(RAGLog.org_id == org_id)
        .where(RAGLog.created_at >= period_start)
    )
    rag_count = rag_count_result.scalar() or 0
    
    # Get usage record for costs
    usage_result = await db.execute(
        select(OrganizationUsage)
        .where(OrganizationUsage.org_id == org_id)
        .where(OrganizationUsage.period_start >= period_start)
    )
    usage_record = usage_result.scalar_one_or_none()
    
    embedding_tokens = usage_record.embedding_tokens_used if usage_record else 0
    llm_in = usage_record.llm_tokens_in if usage_record else 0
    llm_out = usage_record.llm_tokens_out if usage_record else 0
    
    # Estimate cost (rough calculation)
    estimated_cost = (embedding_tokens * 0.00013 / 1000) + (llm_in * 0.01 / 1000) + (llm_out * 0.03 / 1000)
    
    return SuccessResponse(
        data=CurrentUsageResponse(
            period=UsagePeriod(start=period_start, end=period_end),
            plan=PlanInfo(
                name=plan_name,
                limits=PlanLimits(
                    max_documents=max_docs,
                    max_storage_gb=max_storage_gb,
                    max_rag_queries_per_month=max_rag,
                ),
            ),
            usage=UsageDetails(
                documents=UsageMetric(
                    current=doc_count,
                    limit=max_docs,
                    percentage=round((doc_count / max_docs) * 100, 1) if max_docs > 0 else 0,
                ),
                storage_gb=UsageMetric(
                    current=round(storage_gb, 2),
                    limit=max_storage_gb,
                    percentage=round((storage_gb / max_storage_gb) * 100, 1) if max_storage_gb > 0 else 0,
                ),
                rag_queries=UsageMetric(
                    current=rag_count,
                    limit=max_rag,
                    percentage=round((rag_count / max_rag) * 100, 1) if max_rag > 0 else 0,
                ),
            ),
            costs=UsageCosts(
                embedding_tokens=embedding_tokens,
                llm_tokens_in=llm_in,
                llm_tokens_out=llm_out,
                estimated_api_cost_usd=round(estimated_cost, 2),
            ),
        )
    )
