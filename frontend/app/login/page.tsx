'use client';

import { useState } from 'react';
import Link from 'next/link';
import { useRouter } from 'next/navigation';
import { useForm } from 'react-hook-form';
import { zodResolver } from '@hookform/resolvers/zod';
import { z } from 'zod';
import { FileText, Loader2, Eye, EyeOff } from 'lucide-react';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import { Label } from '@/components/ui/label';
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card';
import apiClient from '@/lib/api-client';
import { useAuthStore } from '@/lib/store';
import { ApiResponse, LoginResponse, MeResponse } from '@/lib/types';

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
            // Login
            const loginRes = await apiClient.post<ApiResponse<LoginResponse>>('/auth/login', data);
            const { user, tokens } = loginRes.data.data;

            // Store tokens
            localStorage.setItem('access_token', tokens.access_token);
            localStorage.setItem('refresh_token', tokens.refresh_token);

            // Get organizations
            const meRes = await apiClient.get<ApiResponse<MeResponse>>('/auth/me');
            const { organizations } = meRes.data.data;

            setAuth(user, organizations, tokens);
            router.push('/dashboard');
        } catch (err: any) {
            console.error('Login error details:', err);
            const errorData = err.response?.data;
            const errorMessage = errorData?.error?.message;

            if (errorMessage) {
                setError(errorMessage);
            } else if (err.message) {
                setError(err.message);
            } else {
                setError('Login failed. Please check your connection and try again.');
            }
        } finally {
            setIsLoading(false);
        }
    };

    return (
        <div className="min-h-screen flex items-center justify-center bg-slate-950 relative overflow-hidden px-4">
            {/* Background Effects */}
            <div className="absolute top-[-20%] left-[-10%] w-[50%] h-[50%] bg-blue-600/20 rounded-full blur-[120px]" />
            <div className="absolute bottom-[-20%] right-[-10%] w-[50%] h-[50%] bg-cyan-600/20 rounded-full blur-[120px]" />

            <div className="absolute top-8 left-8 z-20">
                <Link href="/" className="flex items-center gap-2 text-slate-400 hover:text-white transition-colors">
                    <div className="h-8 w-8 rounded-full bg-white/5 border border-white/10 flex items-center justify-center">
                        <FileText className="h-4 w-4" />
                    </div>
                    <span className="text-sm font-medium">Back to Home</span>
                </Link>
            </div>

            <Card className="w-full max-w-md glass border-white/10 relative z-10">
                <CardHeader className="space-y-1 text-center pb-8">
                    <div className="flex justify-center mb-6">
                        <div className="h-14 w-14 rounded-xl bg-gradient-to-br from-blue-500 to-cyan-500 flex items-center justify-center shadow-lg shadow-blue-500/25">
                            <FileText className="h-7 w-7 text-white" />
                        </div>
                    </div>
                    <CardTitle className="text-3xl font-bold text-white tracking-tight">Welcome back</CardTitle>
                    <CardDescription className="text-slate-400 text-base">
                        Sign in to your account to continue
                    </CardDescription>
                </CardHeader>
                <CardContent>
                    <form onSubmit={handleSubmit(onSubmit)} className="space-y-5">
                        {error && (
                            <div className="p-4 rounded-lg bg-red-500/10 border border-red-500/20 text-red-300 text-sm font-medium animate-fadeIn">
                                {error}
                            </div>
                        )}

                        <div className="space-y-2">
                            <Label htmlFor="email" className="text-slate-300 text-sm font-medium">Email</Label>
                            <Input
                                id="email"
                                type="email"
                                placeholder="name@example.com"
                                className="bg-slate-900/50 border-white/10 text-white placeholder:text-slate-600 h-10 focus-visible:ring-blue-500/50 focus-visible:border-blue-500/50 transition-all"
                                {...register('email')}
                            />
                            {errors.email && (
                                <p className="text-red-400 text-xs mt-1 ml-1">{errors.email.message}</p>
                            )}
                        </div>

                        <div className="space-y-2">
                            <div className="flex items-center justify-between">
                                <Label htmlFor="password" className="text-slate-300 text-sm font-medium">Password</Label>
                                <Link href="/forgot-password" className="text-xs text-blue-400 hover:text-blue-300">
                                    Forgot password?
                                </Link>
                            </div>
                            <div className="relative">
                                <Input
                                    id="password"
                                    type={showPassword ? "text" : "password"}
                                    className="bg-slate-900/50 border-white/10 text-white placeholder:text-slate-600 h-10 pr-10 focus-visible:ring-blue-500/50 focus-visible:border-blue-500/50 transition-all"
                                    {...register('password')}
                                />
                                <Button
                                    type="button"
                                    variant="ghost"
                                    size="sm"
                                    className="absolute right-0 top-0 h-full px-3 py-2 hover:bg-transparent text-slate-400 hover:text-white"
                                    onClick={() => setShowPassword(!showPassword)}
                                >
                                    {showPassword ? (
                                        <EyeOff className="h-4 w-4" />
                                    ) : (
                                        <Eye className="h-4 w-4" />
                                    )}
                                </Button>
                            </div>
                            {errors.password && (
                                <p className="text-red-400 text-xs mt-1 ml-1">{errors.password.message}</p>
                            )}
                        </div>

                        <Button
                            type="submit"
                            className="w-full bg-gradient-to-r from-blue-600 to-cyan-600 hover:from-blue-700 hover:to-cyan-700 shadow-lg shadow-blue-500/20 h-10 text-base"
                            disabled={isLoading}
                        >
                            {isLoading && <Loader2 className="mr-2 h-4 w-4 animate-spin" />}
                            Sign In
                        </Button>

                        <p className="text-center text-sm text-slate-400 pt-2">
                            Don&apos;t have an account?{' '}
                            <Link href="/register" className="text-blue-400 hover:text-blue-300 font-medium hover:underline">
                                Sign up
                            </Link>
                        </p>
                    </form>
                </CardContent>
            </Card>
        </div>
    );
}
