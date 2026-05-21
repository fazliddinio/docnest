'use client';

import { useEffect, useState } from 'react';

/**
 * Debounce a value: returns the input value only after it has been
 * stable for `delayMs` milliseconds. Cancels any pending update on
 * re-render and on unmount, so rapid changes never stack timers or
 * emit out-of-order values.
 */
export function useDebouncedValue<T>(value: T, delayMs: number): T {
    const [debounced, setDebounced] = useState<T>(value);

    useEffect(() => {
        const handle = setTimeout(() => setDebounced(value), delayMs);
        return () => clearTimeout(handle);
    }, [value, delayMs]);

    return debounced;
}
