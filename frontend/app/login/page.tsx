'use client';

import { useState } from 'react';
import Link from 'next/link';
import { useRouter } from 'next/navigation';
import { useForm } from 'react-hook-form';
import { zodResolver } from '@hookform/resolvers/zod';
import { z } from 'zod';
import { FileText, Loader2, Eye, EyeOff, Sparkles } from 'lucide-react';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import { Label } from '@/components/ui/label';
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card';
import { useAuthStore } from '@/lib/store';
import { reportClientError } from '@/lib/observability';

const loginSchema = z.object({
    email: z.string().email('Invalid email address'),
    password: z.string().min(1, 'Password is required'),
});

type LoginForm = z.infer<typeof loginSchema>;

export default function LoginPage() {
    const router = useRouter();
    const { setAuth } = useAuthStore();
    const [error, setError] = useState<string | null>(null);
    const [isLoading, setIsLoading] = useState(false);
    const [showPassword, setShowPassword] = useState(false);

    const {
        register,
        handleSubmit,
        formState: { errors },
    } = useForm<LoginForm>({
        resolver: zodResolver(loginSchema),
    });

    const onSubmit = async (data: LoginForm) => {
        setError(null);
        setIsLoading(true);

        try {
            const loginResponse = await fetch('/api/auth/login', {
                method: 'POST',
                credentials: 'include',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify(data),
            });
            const loginPayload = await loginResponse.json();

            if (!loginResponse.ok) {
                setError(loginPayload?.error?.message || loginPayload?.detail || 'Login failed');
                return;
            }

            const meResponse = await fetch('/api/auth/me', { credentials: 'include' });
            const mePayload = await meResponse.json();

            if (!meResponse.ok) {
                setError('Login succeeded but session validation failed');
                return;
            }

            const { user, organizations } = mePayload.data;
            setAuth(user, organizations);

            const next =
                typeof window !== 'undefined'
                    ? new URLSearchParams(window.location.search).get('next') || '/dashboard'
                    : '/dashboard';
            router.push(next);
        } catch (err) {
            reportClientError(err, { surface: 'login' });
            setError('Login failed. Please check your connection and try again.');
        } finally {
            setIsLoading(false);
        }
    };

    return (
        <div className="relative flex min-h-screen items-center justify-center overflow-hidden bg-slate-950 px-4">
            <div className="absolute left-8 top-8 z-20">
                <Link href="/" className="flex items-center gap-2 text-slate-300 transition-colors hover:text-white">
                    <div className="flex h-8 w-8 items-center justify-center rounded-full border border-white/10 bg-white/5">
                        <FileText className="h-4 w-4" />
                    </div>
                    <span className="text-sm font-medium">Back to Home</span>
                </Link>
            </div>

            <Card className="glass relative z-10 w-full max-w-md border-white/10">
                <CardHeader className="space-y-3 pb-8 text-center">
                    <div className="mx-auto flex h-12 w-12 items-center justify-center rounded-xl bg-gradient-to-br from-blue-500 to-cyan-500 shadow-lg shadow-blue-500/30">
                        <Sparkles className="h-6 w-6 text-white" />
                    </div>
                    <CardTitle className="text-3xl font-bold tracking-tight text-white">Welcome back</CardTitle>
                    <CardDescription className="text-base text-slate-300">
                        Sign in to your account to continue
                    </CardDescription>
                </CardHeader>
                <CardContent>
                    <form onSubmit={handleSubmit(onSubmit)} className="space-y-5">
                        {error && (
                            <div
                                role="alert"
                                className="animate-fadeIn rounded-lg border border-red-500/20 bg-red-500/10 p-4 text-sm font-medium text-red-200"
                            >
                                {error}
                            </div>
                        )}

                        <div className="space-y-2">
                            <Label htmlFor="email" className="text-sm font-medium text-slate-200">
                                Email
                            </Label>
                            <Input
                                id="email"
                                type="email"
                                autoComplete="email"
                                placeholder="name@example.com"
                                className="h-10 border-white/10 bg-slate-900/50 text-white"
                                {...register('email')}
                            />
                            {errors.email && (
                                <p className="ml-1 mt-1 text-xs text-red-300">{errors.email.message}</p>
                            )}
                        </div>

                        <div className="space-y-2">
                            <Label htmlFor="password" className="text-sm font-medium text-slate-200">
                                Password
                            </Label>
                            <div className="relative">
                                <Input
                                    id="password"
                                    type={showPassword ? 'text' : 'password'}
                                    autoComplete="current-password"
                                    className="h-10 border-white/10 bg-slate-900/50 pr-10 text-white"
                                    {...register('password')}
                                />
                                <Button
                                    type="button"
                                    variant="ghost"
                                    size="sm"
                                    aria-label={showPassword ? 'Hide password' : 'Show password'}
                                    className="absolute right-0 top-0 h-full px-3 hover:bg-transparent"
                                    onClick={() => setShowPassword(!showPassword)}
                                >
                                    {showPassword ? <EyeOff className="h-4 w-4" /> : <Eye className="h-4 w-4" />}
                                </Button>
                            </div>
                            {errors.password && (
                                <p className="ml-1 mt-1 text-xs text-red-300">{errors.password.message}</p>
                            )}
                        </div>

                        <Button
                            type="submit"
                            className="h-10 w-full bg-gradient-to-r from-blue-600 to-cyan-600 hover:from-blue-700 hover:to-cyan-700"
                            disabled={isLoading}
                        >
                            {isLoading && <Loader2 className="mr-2 h-4 w-4 animate-spin" />}
                            Sign In
                        </Button>

                        <p className="pt-2 text-center text-sm text-slate-400">
                            Don&apos;t have an account?{' '}
                            <Link
                                href="/register"
                                className="font-medium text-blue-400 hover:text-blue-300 hover:underline"
                            >
                                Create one
                            </Link>
                        </p>
                    </form>
                </CardContent>
            </Card>
        </div>
    );
}
