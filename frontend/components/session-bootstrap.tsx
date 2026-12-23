'use client';

import { useEffect } from 'react';
import { useAuthStore } from '@/lib/store';
import { useMe } from '@/lib/queries';

/** Validates httpOnly session on load and hydrates auth store from server. */
export function SessionBootstrap({ children }: { children: React.ReactNode }) {
    const { setAuth, isAuthenticated, _hasRehydrated } = useAuthStore();
    const { data, isError, isFetched } = useMe(isAuthenticated && _hasRehydrated);

    useEffect(() => {
        if (data) {
            setAuth(data.user, data.organizations);
        }
    }, [data, setAuth]);

    useEffect(() => {
        if (isError && isFetched && isAuthenticated) {
            useAuthStore.getState().logout();
        }
    }, [isError, isFetched, isAuthenticated]);

    return <>{children}</>;
}
