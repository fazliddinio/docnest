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
import { ApiResponse, AuthResponse } from '@/lib/types';

const registerSchema = z.object({
    email: z.string().email('Invalid email address'),
    name: z.string().min(2, 'Name must be at least 2 characters'),
    organization_name: z.string().min(2, 'Organization name is required'),
    password: z
        .string()
        .min(12, 'Password must be at least 12 characters')
        .regex(/[A-Z]/, 'Password must contain an uppercase letter')
        .regex(/[a-z]/, 'Password must contain a lowercase letter')
        .regex(/[0-9]/, 'Password must contain a number')
        .regex(/[^A-Za-z0-9]/, 'Password must contain a special character'),
    confirmPassword: z.string(),
}).refine((data) => data.password === data.confirmPassword, {
    message: "Passwords don't match",
    path: ['confirmPassword'],
});

type RegisterForm = z.infer<typeof registerSchema>;

export default function RegisterPage() {
    const router = useRouter();
    const { setAuth } = useAuthStore();
    const [error, setError] = useState<string | null>(null);
    const [isLoading, setIsLoading] = useState(false);
    const [showPassword, setShowPassword] = useState(false);
    const [showConfirmPassword, setShowConfirmPassword] = useState(false);

    const {
        register,
        handleSubmit,
        formState: { errors },
    } = useForm<RegisterForm>({
        resolver: zodResolver(registerSchema),
    });

    const onSubmit = async (data: RegisterForm) => {
        setError(null);
        setIsLoading(true);

        try {
            const response = await apiClient.post<ApiResponse<AuthResponse>>('/auth/register', {
                email: data.email,
                name: data.name,
                password: data.password,
                organization_name: data.organization_name,
            });

            const { user, organization, tokens } = response.data.data;
            setAuth(user, [organization], tokens);
            router.push('/dashboard');
        } catch (err: any) {
            console.error('Registration error details:', err);
            const errorData = err.response?.data;
            const errorMessage = errorData?.error?.message;
            const errorDetails = errorData?.error?.details;

            if (errorMessage) {
                if (errorMessage === 'Validation error' && errorDetails) {
                    // Flatten validation errors if they exist
                    const details = Object.entries(errorDetails)
                        .map(([field, msg]) => `${field}: ${msg}`)
                        .join(', ');
                    setError(`Validation error: ${details}`);
                } else {
                    setError(errorMessage);
                }
            } else if (err.message) {
                // Fallback for network errors (e.g. "Network Error")
                setError(err.message);
            } else {
                setError('Registration failed. Please check your connection and try again.');
            }
        } finally {
            setIsLoading(false);
        }
    };

    return (
        <div className="min-h-screen flex items-center justify-center bg-slate-950 relative overflow-hidden px-4 py-12">
            {/* Background Effects */}
            <div className="absolute top-[-20%] right-[-10%] w-[50%] h-[50%] bg-blue-600/20 rounded-full blur-[120px]" />
            <div className="absolute bottom-[-20%] left-[-10%] w-[50%] h-[50%] bg-purple-600/20 rounded-full blur-[120px]" />

            <div className="absolute top-8 left-8 z-20">
                <Link href="/" className="flex items-center gap-2 text-slate-400 hover:text-white transition-colors">
                    <div className="h-8 w-8 rounded-full bg-white/5 border border-white/10 flex items-center justify-center">
                        <FileText className="h-4 w-4" />
                    </div>
                    <span className="text-sm font-medium">Back to Home</span>
                </Link>
            </div>

            <Card className="w-full max-w-md glass border-white/10 relative z-10">
                <CardHeader className="space-y-1 text-center pb-6">
                    <div className="flex justify-center mb-6">
                        <div className="h-14 w-14 rounded-xl bg-gradient-to-br from-blue-500 to-cyan-500 flex items-center justify-center shadow-lg shadow-blue-500/25">
                            <FileText className="h-7 w-7 text-white" />
                        </div>
                    </div>
                    <CardTitle className="text-3xl font-bold text-white tracking-tight">Create an account</CardTitle>
                    <CardDescription className="text-slate-400 text-base">
                        Start your 14-day free trial
                    </CardDescription>
                </CardHeader>
                <CardContent>
                    <form onSubmit={handleSubmit(onSubmit)} className="space-y-4">
                        {error && (
                            <div className="p-4 rounded-lg bg-red-500/10 border border-red-500/20 text-red-300 text-sm font-medium animate-fadeIn">
                                {error}
                            </div>
                        )}

                        <div className="space-y-2">
                            <Label htmlFor="name" className="text-slate-300 text-sm font-medium">Full Name</Label>
                            <Input
                                id="name"
                                placeholder="John Doe"
                                className="bg-slate-900/50 border-white/10 text-white placeholder:text-slate-600 h-10 focus-visible:ring-blue-500/50 focus-visible:border-blue-500/50 transition-all"
                                {...register('name')}
                            />
                            {errors.name && <p className="text-red-400 text-xs mt-1 ml-1">{errors.name.message}</p>}
                        </div>

                        <div className="space-y-2">
                            <Label htmlFor="email" className="text-slate-300 text-sm font-medium">Email</Label>
                            <Input
                                id="email"
                                type="email"
                                placeholder="name@example.com"
                                className="bg-slate-900/50 border-white/10 text-white placeholder:text-slate-600 h-10 focus-visible:ring-blue-500/50 focus-visible:border-blue-500/50 transition-all"
                                {...register('email')}
                            />
                            {errors.email && <p className="text-red-400 text-xs mt-1 ml-1">{errors.email.message}</p>}
                        </div>

                        <div className="space-y-2">
                            <Label htmlFor="organization_name" className="text-slate-300 text-sm font-medium">Organization Name</Label>
                            <Input
                                id="organization_name"
                                placeholder="Acme Inc."
                                className="bg-slate-900/50 border-white/10 text-white placeholder:text-slate-600 h-10 focus-visible:ring-blue-500/50 focus-visible:border-blue-500/50 transition-all"
                                {...register('organization_name')}
                            />
                            {errors.organization_name && <p className="text-red-400 text-xs mt-1 ml-1">{errors.organization_name.message}</p>}
                        </div>

                        <div className="space-y-2">
                            <Label htmlFor="password" className="text-slate-300 text-sm font-medium">Password</Label>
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
                            {errors.password && <p className="text-red-400 text-xs mt-1 ml-1">{errors.password.message}</p>}
                        </div>

                        <div className="space-y-2">
                            <Label htmlFor="confirmPassword" className="text-slate-300 text-sm font-medium">Confirm Password</Label>
                            <div className="relative">
                                <Input
                                    id="confirmPassword"
                                    type={showConfirmPassword ? "text" : "password"}
                                    className="bg-slate-900/50 border-white/10 text-white placeholder:text-slate-600 h-10 pr-10 focus-visible:ring-blue-500/50 focus-visible:border-blue-500/50 transition-all"
                                    {...register('confirmPassword')}
                                />
                                <Button
                                    type="button"
                                    variant="ghost"
                                    size="sm"
                                    className="absolute right-0 top-0 h-full px-3 py-2 hover:bg-transparent text-slate-400 hover:text-white"
                                    onClick={() => setShowConfirmPassword(!showConfirmPassword)}
                                >
                                    {showConfirmPassword ? (
                                        <EyeOff className="h-4 w-4" />
                                    ) : (
                                        <Eye className="h-4 w-4" />
                                    )}
                                </Button>
                            </div>
                            {errors.confirmPassword && <p className="text-red-400 text-xs mt-1 ml-1">{errors.confirmPassword.message}</p>}
                        </div>

                        <Button
                            type="submit"
                            className="w-full bg-gradient-to-r from-blue-600 to-cyan-600 hover:from-blue-700 hover:to-cyan-700 shadow-lg shadow-blue-500/20 h-10 text-base mt-2"
                            disabled={isLoading}
                        >
                            {isLoading && <Loader2 className="mr-2 h-4 w-4 animate-spin" />}
                            Create Account
                        </Button>

                        <p className="text-center text-sm text-slate-400 pt-2">
                            Already have an account?{' '}
                            <Link href="/login" className="text-blue-400 hover:text-blue-300 font-medium hover:underline">
                                Sign in
                            </Link>
                        </p>
                    </form>
                </CardContent>
            </Card>
        </div>
    );
}
