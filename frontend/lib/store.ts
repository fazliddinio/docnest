'use client';

import { create } from 'zustand';
import { persist } from 'zustand/middleware';
import { User, Organization } from '@/lib/types';

interface AuthState {
    user: User | null;
    organizations: Organization[];
    currentOrg: Organization | null;
    accessToken: string | null;
    refreshToken: string | null;
    isAuthenticated: boolean;

    setAuth: (user: User, orgs: Organization[], tokens: { access_token: string; refresh_token: string }) => void;
    setCurrentOrg: (org: Organization) => void;
    logout: () => void;
    _hasRehydrated: boolean;
    setHasRehydrated: (state: boolean) => void;
}

export const useAuthStore = create<AuthState>()(
    persist(
        (set) => ({
            user: null,
            organizations: [],
            currentOrg: null,
            accessToken: null,
            refreshToken: null,
            isAuthenticated: false,

            setAuth: (user, organizations, tokens) => {
                if (typeof window !== 'undefined') {
                    localStorage.setItem('access_token', tokens.access_token);
                    localStorage.setItem('refresh_token', tokens.refresh_token);
                }
                set({
                    user,
                    organizations,
                    currentOrg: organizations[0] || null,
                    accessToken: tokens.access_token,
                    refreshToken: tokens.refresh_token,
                    isAuthenticated: true,
                });
            },

            setCurrentOrg: (org) => set({ currentOrg: org }),

            logout: () => {
                if (typeof window !== 'undefined') {
                    localStorage.removeItem('access_token');
                    localStorage.removeItem('refresh_token');
                }
                set({
                    user: null,
                    organizations: [],
                    currentOrg: null,
                    accessToken: null,
                    refreshToken: null,
                    isAuthenticated: false,
                });
            },
            _hasRehydrated: false,
            setHasRehydrated: (state) => set({ _hasRehydrated: state }),
        }),
        {
            name: 'auth-storage',
            partialize: (state) => ({
                user: state.user,
                organizations: state.organizations,
                currentOrg: state.currentOrg,
                isAuthenticated: state.isAuthenticated,
            }),
            onRehydrateStorage: () => (state) => {
                state?.setHasRehydrated(true);
            },
        }
    )
);
