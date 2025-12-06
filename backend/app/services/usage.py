"""Usage tracking service for subscription limits."""

from datetime import datetime, timezone
from uuid import UUID

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.subscription import OrganizationUsage, Plan


class UsageService:
    """Service for tracking and checking usage limits."""
    
    async def get_current_usage(
        self,
        org_id: UUID,
        db: AsyncSession,
    ) -> OrganizationUsage | None:
        """Get current billing period usage.
        
        Args:
            org_id: Organization ID.
            db: Database session.
            
        Returns:
            Current usage record or None.
        """
        now = datetime.now(timezone.utc)
        result = await db.execute(
            select(OrganizationUsage)
            .where(OrganizationUsage.org_id == org_id)
            .where(OrganizationUsage.period_start <= now)
            .where(OrganizationUsage.period_end > now)
        )
        return result.scalar_one_or_none()
    
    async def increment_document_count(
        self,
        org_id: UUID,
        db: AsyncSession,
        count: int = 1,
    ) -> None:
        """Increment document count.
        
        Args:
            org_id: Organization ID.
            db: Database session.
            count: Number to increment by.
        """
        usage = await self.get_current_usage(org_id, db)
        if usage:
            usage.document_count += count
            await db.commit()
    
    async def increment_storage(
        self,
        org_id: UUID,
        db: AsyncSession,
        bytes_added: int,
    ) -> None:
        """Increment storage usage.
        
        Args:
            org_id: Organization ID.
            db: Database session.
            bytes_added: Bytes to add.
        """
        usage = await self.get_current_usage(org_id, db)
        if usage:
            usage.storage_bytes += bytes_added
            await db.commit()
    
    async def increment_rag_query(
        self,
        org_id: UUID,
        db: AsyncSession,
        tokens_in: int = 0,
        tokens_out: int = 0,
    ) -> None:
        """Increment RAG query count and tokens.
        
        Args:
            org_id: Organization ID.
            db: Database session.
            tokens_in: Input tokens used.
            tokens_out: Output tokens used.
        """
        usage = await self.get_current_usage(org_id, db)
        if usage:
            usage.rag_query_count += 1
            usage.llm_tokens_in += tokens_in
            usage.llm_tokens_out += tokens_out
            await db.commit()
    
    async def increment_search_query(
        self,
        org_id: UUID,
        db: AsyncSession,
    ) -> None:
        """Increment search query count.
        
        Args:
            org_id: Organization ID.
            db: Database session.
        """
        usage = await self.get_current_usage(org_id, db)
        if usage:
            usage.search_query_count += 1
            await db.commit()
    
    async def check_document_limit(
        self,
        org_id: UUID,
        db: AsyncSession,
    ) -> tuple[bool, int, int]:
        """Check if org is within document limit.
        
        Args:
            org_id: Organization ID.
            db: Database session.
            
        Returns:
            Tuple of (is_allowed, current_count, max_count).
        """
        usage = await self.get_current_usage(org_id, db)
        if not usage:
            return True, 0, 999999
        
        # Get plan limit
        from app.models.subscription import OrganizationSubscription
        result = await db.execute(
            select(Plan)
            .join(OrganizationSubscription)
            .where(OrganizationSubscription.org_id == org_id)
        )
        plan = result.scalar_one_or_none()
        
        if not plan:
            return True, usage.document_count, 999999
        
        return (
            usage.document_count < plan.max_documents,
            usage.document_count,
            plan.max_documents,
        )
    
    async def check_rag_limit(
        self,
        org_id: UUID,
        db: AsyncSession,
    ) -> tuple[bool, int, int]:
        """Check if org is within RAG query limit.
        
        Args:
            org_id: Organization ID.
            db: Database session.
            
        Returns:
            Tuple of (is_allowed, current_count, max_count).
        """
        usage = await self.get_current_usage(org_id, db)
        if not usage:
            return True, 0, 999999
        
        from app.models.subscription import OrganizationSubscription
        result = await db.execute(
            select(Plan)
            .join(OrganizationSubscription)
            .where(OrganizationSubscription.org_id == org_id)
        )
        plan = result.scalar_one_or_none()
        
        if not plan:
            return True, usage.rag_query_count, 999999
        
        return (
            usage.rag_query_count < plan.max_rag_queries_per_month,
            usage.rag_query_count,
            plan.max_rag_queries_per_month,
        )


# Singleton instance
usage_service = UsageService()
