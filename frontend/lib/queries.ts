'use client';

import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query';
import apiClient from '@/lib/api-client';
import {
    ApiResponse,
    PaginatedResponse,
    Document,
    DocumentDetail,
    DocumentListItem,
    SearchResponse,
    RAGResponse,
    MeResponse,
    Organization,
    OrganizationStats,
    Member,
    UserUpdate,
    User,
    PasswordChange,
} from '@/lib/types';

// Auth queries
export function useMe(enabled = true) {
    return useQuery({
        queryKey: ['me'],
        queryFn: async () => {
            const response = await fetch('/api/auth/me', { credentials: 'include', cache: 'no-store' });
            if (!response.ok) {
                throw new Error('Not authenticated');
            }
            const payload = await response.json();
            return payload.data as MeResponse;
        },
        retry: false,
        enabled,
    });
}

export function useUpdateProfile() {
    const queryClient = useQueryClient();

    return useMutation({
        mutationFn: async (data: UserUpdate) => {
            const { data: response } = await apiClient.put<ApiResponse<User>>('/auth/me', data);
            return response.data;
        },
        onSuccess: () => {
            queryClient.invalidateQueries({ queryKey: ['me'] });
        },
    });
}

export function useChangePassword() {
    return useMutation({
        mutationFn: async (data: PasswordChange) => {
            await apiClient.post<ApiResponse<null>>('/auth/change-password', data);
        },
    });
}

// Organization queries
export function useOrganizations() {
    return useQuery({
        queryKey: ['organizations'],
        queryFn: async () => {
            const { data } = await apiClient.get<ApiResponse<PaginatedResponse<Organization>>>('/organizations');
            return data.data;
        },
    });
}

export function useOrganization(orgId: string) {
    return useQuery({
        queryKey: ['organization', orgId],
        queryFn: async () => {
            const { data } = await apiClient.get<ApiResponse<Organization>>(`/organizations/${orgId}`);
            return data.data;
        },
        enabled: !!orgId,
    });
}

export function useMembers(orgId: string) {
    return useQuery({
        queryKey: ['members', orgId],
        queryFn: async () => {
            const { data } = await apiClient.get<ApiResponse<PaginatedResponse<Member>>>(`/organizations/${orgId}/members`);
            return data.data;
        },
        enabled: !!orgId,
    });
}

export function useOrganizationStats(orgId: string) {
    return useQuery({
        queryKey: ['stats', orgId],
        queryFn: async () => {
            const { data } = await apiClient.get<ApiResponse<OrganizationStats>>(`/organizations/${orgId}/dashboard-stats`);
            return data.data;
        },
        enabled: !!orgId,
    });
}

// Document queries
export function useDocuments(orgId: string, params?: { status?: string; category?: string; page?: number; search?: string }) {
    return useQuery({
        queryKey: ['documents', orgId, params],
        queryFn: async () => {
            const { data } = await apiClient.get<ApiResponse<PaginatedResponse<DocumentListItem>>>(
                `/organizations/${orgId}/documents`,
                { params }
            );
            return data.data;
        },
        enabled: !!orgId,
    });
}

export function useDocument(orgId: string, docId: string) {
    return useQuery({
        queryKey: ['document', orgId, docId],
        queryFn: async () => {
            const { data } = await apiClient.get<ApiResponse<DocumentDetail>>(
                `/organizations/${orgId}/documents/${docId}`,
            );
            return data.data;
        },
        enabled: !!orgId && !!docId,
    });
}

// Document mutations
export function useUploadDocument(orgId: string) {
    const queryClient = useQueryClient();

    return useMutation({
        mutationFn: async ({
            file,
            category,
            onProgress,
        }: {
            file: File;
            category?: string;
            onProgress?: (percent: number) => void;
        }) => {
            const formData = new FormData();
            formData.append('file', file);
            if (category) formData.append('category', category);

            const { data } = await apiClient.post<ApiResponse<Document>>(
                `/organizations/${orgId}/documents`,
                formData,
                {
                    onUploadProgress: (event) => {
                        if (!event.total) return;
                        onProgress?.(Math.round((event.loaded / event.total) * 100));
                    },
                },
            );
            return data.data;
        },
        onSuccess: () => {
            queryClient.invalidateQueries({ queryKey: ['documents', orgId] });
        },
    });
}

export function useDeleteDocument(orgId: string) {
    const queryClient = useQueryClient();

    return useMutation({
        mutationFn: async (docId: string) => {
            await apiClient.delete(`/organizations/${orgId}/documents/${docId}`);
        },
        onSuccess: () => {
            queryClient.invalidateQueries({ queryKey: ['documents', orgId] });
        },
    });
}

// Search mutations
export function useSearch(orgId: string) {
    return useMutation({
        mutationFn: async (params: { query: string; mode?: string; limit?: number }) => {
            const { data } = await apiClient.post<ApiResponse<SearchResponse>>(
                `/organizations/${orgId}/search`,
                params
            );
            return data.data;
        },
    });
}

export function useRAG(orgId: string) {
    return useMutation({
        mutationFn: async (params: { question: string; filters?: object; config?: object }) => {
            const { data } = await apiClient.post<ApiResponse<RAGResponse>>(
                `/organizations/${orgId}/rag/answer`,
                params
            );
            return data.data;
        },
    });
}

// Member mutations
export function useInviteMember(orgId: string) {
    const queryClient = useQueryClient();

    return useMutation({
        mutationFn: async (params: { email: string; role: string }) => {
            const { data } = await apiClient.post(`/organizations/${orgId}/members/invite`, params);
            return data.data;
        },
        onSuccess: () => {
            queryClient.invalidateQueries({ queryKey: ['members', orgId] });
        },
    });
}

export function useUpdateMemberRole(orgId: string) {
    const queryClient = useQueryClient();

    return useMutation({
        mutationFn: async ({ userId, role }: { userId: string; role: string }) => {
            const { data } = await apiClient.patch(`/organizations/${orgId}/members/${userId}/role`, { role });
            return data.data;
        },
        onSuccess: () => {
            queryClient.invalidateQueries({ queryKey: ['members', orgId] });
        },
    });
}

export function useRemoveMember(orgId: string) {
    const queryClient = useQueryClient();

    return useMutation({
        mutationFn: async (userId: string) => {
            await apiClient.delete(`/organizations/${orgId}/members/${userId}`);
        },
        onSuccess: () => {
            queryClient.invalidateQueries({ queryKey: ['members', orgId] });
        },
    });
}
