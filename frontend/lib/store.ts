'use client';

import { create } from 'zustand';
import { persist } from 'zustand/middleware';
import { User, Organization } from '@/lib/types';

interface AuthState {
    user: User | null;
    organizations: Organization[];
    currentOrg: Organization | null;
    isAuthenticated: boolean;

    setAuth: (user: User, orgs: Organization[]) => void;
    setCurrentOrg: (org: Organization) => void;
    logout: () => Promise<void>;
    _hasRehydrated: boolean;
    setHasRehydrated: (state: boolean) => void;
}

export const useAuthStore = create<AuthState>()(
    persist(
        (set) => ({
            user: null,
            organizations: [],
            currentOrg: null,
            isAuthenticated: false,

            setAuth: (user, organizations) => {
                set({
                    user,
                    organizations,
                    currentOrg: organizations[0] || null,
                    isAuthenticated: true,
                });
            },

            setCurrentOrg: (org) => set({ currentOrg: org }),

            logout: async () => {
                await fetch('/api/auth/logout', {
                    method: 'POST',
                    credentials: 'include',
                });
                set({
                    user: null,
                    organizations: [],
                    currentOrg: null,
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
        },
    ),
);
