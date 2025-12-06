'use client';

import { useForm } from 'react-hook-form';
import { zodResolver } from '@hookform/resolvers/zod';
import { z } from 'zod';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import { Label } from '@/components/ui/label';
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card';
import { useAuthStore } from '@/lib/store';
import { Tabs, TabsContent, TabsList, TabsTrigger } from '@/components/ui/tabs';
import { Bell, User, CreditCard, Shield } from 'lucide-react';
import { useToast } from '@/components/ui/use-toast';
import { useUpdateProfile, useChangePassword } from '@/lib/queries';
import { Loader2 } from 'lucide-react';

const profileSchema = z.object({
    name: z.string().min(2, 'Name must be at least 2 characters'),
    email: z.string().email(),
});

type ProfileForm = z.infer<typeof profileSchema>;

const passwordSchema = z.object({
    current_password: z.string().min(1, 'Current password is required'),
    new_password: z.string().min(12, 'Password must be at least 12 characters')
        .regex(/[A-Z]/, 'Must contain at least one uppercase letter')
        .regex(/[a-z]/, 'Must contain at least one lowercase letter')
        .regex(/[0-9]/, 'Must contain at least one number')
        .regex(/[^A-Za-z0-9]/, 'Must contain at least one special character'),
    confirm_password: z.string()
}).refine((data) => data.new_password === data.confirm_password, {
    message: "Passwords don't match",
    path: ["confirm_password"],
});

type PasswordForm = z.infer<typeof passwordSchema>;

export default function SettingsPage() {
    const { user } = useAuthStore();
    const { toast } = useToast();

    const updateProfile = useUpdateProfile();
    const changePassword = useChangePassword();

    const {
        register,
        handleSubmit,
        formState: { errors, isSubmitting: isProfileSubmitting },
    } = useForm<ProfileForm>({
        resolver: zodResolver(profileSchema),
        defaultValues: {
            name: user?.name || '',
            email: user?.email || '',
        },
    });

    const {
        register: registerPassword,
        handleSubmit: handleSubmitPassword,
        formState: { errors: passwordErrors, isSubmitting: isPasswordSubmitting },
        reset: resetPassword,
    } = useForm<PasswordForm>({
        resolver: zodResolver(passwordSchema),
    });

    const onSubmit = async (data: ProfileForm) => {
        try {
            await updateProfile.mutateAsync({ name: data.name });
            toast({
                title: "Profile updated",
                description: "Your profile has been updated successfully.",
            });
        } catch (error) {
            toast({
                title: "Error",
                description: "Failed to update profile. Please try again.",
                variant: "destructive",
            });
        }
    };

    const onPasswordSubmit = async (data: PasswordForm) => {
        try {
            await changePassword.mutateAsync({
                current_password: data.current_password,
                new_password: data.new_password,
            });
            toast({
                title: "Password updated",
                description: "Your password has been changed successfully.",
            });
            resetPassword();
        } catch (error) {
            toast({
                title: "Error",
                description: "Failed to update password. Please check your current password.",
                variant: "destructive",
            });
        }
    };

    return (
        <div className="space-y-6">
            <div>
                <h1 className="text-2xl font-bold text-white tracking-tight">Settings</h1>
                <p className="text-slate-400">Manage your account settings and preferences.</p>
            </div>

            <Tabs defaultValue="profile" className="flex flex-col md:flex-row gap-6">
                <TabsList className="flex flex-col h-fit bg-transparent space-y-2 w-full md:w-[250px] p-0 justify-start">
                    <TabsTrigger
                        value="profile"
                        className="w-full justify-start px-4 py-3 data-[state=active]:bg-slate-800 data-[state=active]:text-white text-slate-400 hover:text-white"
                    >
                        <User className="mr-2 h-4 w-4" />
                        Profile
                    </TabsTrigger>
                    <TabsTrigger
                        value="notifications"
                        className="w-full justify-start px-4 py-3 data-[state=active]:bg-slate-800 data-[state=active]:text-white text-slate-400 hover:text-white"
                    >
                        <Bell className="mr-2 h-4 w-4" />
                        Notifications
                    </TabsTrigger>
                    <TabsTrigger
                        value="security"
                        className="w-full justify-start px-4 py-3 data-[state=active]:bg-slate-800 data-[state=active]:text-white text-slate-400 hover:text-white"
                    >
                        <Shield className="mr-2 h-4 w-4" />
                        Security
                    </TabsTrigger>
                    <TabsTrigger
                        value="billing"
                        className="w-full justify-start px-4 py-3 data-[state=active]:bg-slate-800 data-[state=active]:text-white text-slate-400 hover:text-white"
                    >
                        <CreditCard className="mr-2 h-4 w-4" />
                        Billing
                    </TabsTrigger>
                </TabsList>

                <div className="flex-1">
                    <TabsContent value="profile" className="mt-0 space-y-6">
                        <Card className="glass border-white/5 bg-slate-900/40">
                            <CardHeader>
                                <CardTitle className="text-white">Profile Information</CardTitle>
                                <CardDescription>Update your account details.</CardDescription>
                            </CardHeader>
                            <CardContent>
                                <form onSubmit={handleSubmit(onSubmit)} className="space-y-4">
                                    <div className="space-y-2">
                                        <Label htmlFor="name" className="text-slate-300">Display Name</Label>
                                        <Input
                                            id="name"
                                            className="bg-slate-900/50 border-slate-700 text-white"
                                            {...register('name')}
                                        />
                                        {errors.name && <p className="text-red-400 text-sm">{errors.name.message}</p>}
                                    </div>
                                    <div className="space-y-2">
                                        <Label htmlFor="email" className="text-slate-300">Email</Label>
                                        <Input
                                            id="email"
                                            type="email"
                                            disabled
                                            className="bg-slate-900/50 border-slate-700 text-slate-500 cursor-not-allowed"
                                            {...register('email')}
                                        />
                                        <p className="text-xs text-slate-500">Email cannot be changed.</p>
                                    </div>
                                    <div className="pt-4">
                                        <Button
                                            type="submit"
                                            className="bg-blue-600 hover:bg-blue-700"
                                            disabled={isProfileSubmitting}
                                        >
                                            {isProfileSubmitting && <Loader2 className="mr-2 h-4 w-4 animate-spin" />}
                                            Save Changes
                                        </Button>
                                    </div>
                                </form>
                            </CardContent>
                        </Card>
                    </TabsContent>

                    <TabsContent value="billing" className="mt-0">
                        <Card className="glass border-white/5 bg-slate-900/40">
                            <CardHeader>
                                <CardTitle className="text-white">Plan & Billing</CardTitle>
                                <CardDescription>Manage your subscription.</CardDescription>
                            </CardHeader>
                            <CardContent className="space-y-6">
                                <div className="p-4 rounded-lg bg-blue-500/10 border border-blue-500/20 flex justify-between items-center">
                                    <div>
                                        <h4 className="font-semibold text-white">Pro Plan (Trial)</h4>
                                        <p className="text-sm text-slate-400">12 days remaining</p>
                                    </div>
                                    <Button variant="outline" className="border-blue-500/30 text-blue-400 hover:bg-blue-500/10">
                                        Upgrade
                                    </Button>
                                </div>

                                {/* Payment Methods */}
                                <div className="space-y-3">
                                    <h4 className="text-sm font-medium text-white">Payment Method</h4>
                                    <div className="p-4 rounded-lg bg-slate-800/50 border border-slate-700 flex items-center justify-between">
                                        <div className="flex items-center gap-3">
                                            <div className="w-12 h-8 rounded bg-gradient-to-r from-blue-600 to-blue-400 flex items-center justify-center">
                                                <CreditCard className="h-4 w-4 text-white" />
                                            </div>
                                            <div>
                                                <p className="text-sm font-medium text-white">•••• •••• •••• 4242</p>
                                                <p className="text-xs text-slate-400">Expires 12/25</p>
                                            </div>
                                        </div>
                                        <Button variant="ghost" size="sm" className="text-slate-400 hover:text-white">
                                            Update
                                        </Button>
                                    </div>
                                    <Button variant="outline" className="w-full border-dashed border-slate-700 text-slate-400 hover:text-white hover:border-slate-600">
                                        + Add Payment Method
                                    </Button>
                                </div>

                                {/* Billing History */}
                                <div className="space-y-3">
                                    <h4 className="text-sm font-medium text-white">Billing History</h4>
                                    <div className="space-y-2">
                                        <div className="flex items-center justify-between p-3 rounded-lg bg-slate-800/30">
                                            <div>
                                                <p className="text-sm text-white">Pro Plan - Monthly</p>
                                                <p className="text-xs text-slate-400">Dec 1, 2024</p>
                                            </div>
                                            <div className="text-right">
                                                <p className="text-sm font-medium text-white">$29.00</p>
                                                <p className="text-xs text-emerald-400">Paid</p>
                                            </div>
                                        </div>
                                        <div className="flex items-center justify-between p-3 rounded-lg bg-slate-800/30">
                                            <div>
                                                <p className="text-sm text-white">Pro Plan - Monthly</p>
                                                <p className="text-xs text-slate-400">Nov 1, 2024</p>
                                            </div>
                                            <div className="text-right">
                                                <p className="text-sm font-medium text-white">$29.00</p>
                                                <p className="text-xs text-emerald-400">Paid</p>
                                            </div>
                                        </div>
                                    </div>
                                </div>
                            </CardContent>
                        </Card>
                    </TabsContent>

                    <TabsContent value="notifications" className="mt-0">
                        <Card className="glass border-white/5 bg-slate-900/40">
                            <CardHeader>
                                <CardTitle className="text-white">Notifications</CardTitle>
                                <CardDescription>Choose what you want to be notified about.</CardDescription>
                            </CardHeader>
                            <CardContent className="space-y-6">
                                <div className="space-y-4">
                                    <h4 className="text-sm font-medium text-white">Email Notifications</h4>
                                    <div className="space-y-3">
                                        <label className="flex items-center justify-between p-3 rounded-lg bg-slate-800/50 hover:bg-slate-800 transition-colors cursor-pointer">
                                            <div>
                                                <p className="text-sm font-medium text-white">Document Processing</p>
                                                <p className="text-xs text-slate-400">Get notified when documents finish processing</p>
                                            </div>
                                            <input type="checkbox" defaultChecked className="w-4 h-4 rounded border-slate-600 bg-slate-800 text-blue-600 focus:ring-blue-600" />
                                        </label>
                                        <label className="flex items-center justify-between p-3 rounded-lg bg-slate-800/50 hover:bg-slate-800 transition-colors cursor-pointer">
                                            <div>
                                                <p className="text-sm font-medium text-white">Team Updates</p>
                                                <p className="text-xs text-slate-400">New members, role changes, etc.</p>
                                            </div>
                                            <input type="checkbox" defaultChecked className="w-4 h-4 rounded border-slate-600 bg-slate-800 text-blue-600 focus:ring-blue-600" />
                                        </label>
                                        <label className="flex items-center justify-between p-3 rounded-lg bg-slate-800/50 hover:bg-slate-800 transition-colors cursor-pointer">
                                            <div>
                                                <p className="text-sm font-medium text-white">Usage Alerts</p>
                                                <p className="text-xs text-slate-400">Approaching quota limits</p>
                                            </div>
                                            <input type="checkbox" defaultChecked className="w-4 h-4 rounded border-slate-600 bg-slate-800 text-blue-600 focus:ring-blue-600" />
                                        </label>
                                        <label className="flex items-center justify-between p-3 rounded-lg bg-slate-800/50 hover:bg-slate-800 transition-colors cursor-pointer">
                                            <div>
                                                <p className="text-sm font-medium text-white">Weekly Digest</p>
                                                <p className="text-xs text-slate-400">Summary of activity and insights</p>
                                            </div>
                                            <input type="checkbox" className="w-4 h-4 rounded border-slate-600 bg-slate-800 text-blue-600 focus:ring-blue-600" />
                                        </label>
                                        <label className="flex items-center justify-between p-3 rounded-lg bg-slate-800/50 hover:bg-slate-800 transition-colors cursor-pointer">
                                            <div>
                                                <p className="text-sm font-medium text-white">Product Updates</p>
                                                <p className="text-xs text-slate-400">New features and improvements</p>
                                            </div>
                                            <input type="checkbox" className="w-4 h-4 rounded border-slate-600 bg-slate-800 text-blue-600 focus:ring-blue-600" />
                                        </label>
                                    </div>
                                </div>
                                <div className="pt-4">
                                    <Button className="bg-blue-600 hover:bg-blue-700">
                                        Save Preferences
                                    </Button>
                                </div>
                            </CardContent>
                        </Card>
                    </TabsContent>

                    <TabsContent value="security" className="mt-0">
                        <Card className="glass border-white/5 bg-slate-900/40">
                            <CardHeader>
                                <CardTitle className="text-white">Security</CardTitle>
                                <CardDescription>Manage your password and security settings.</CardDescription>
                            </CardHeader>
                            <CardContent>
                                <form onSubmit={handleSubmitPassword(onPasswordSubmit)} className="space-y-4">
                                    <div className="space-y-2">
                                        <Label htmlFor="current_password" className="text-slate-300">Current Password</Label>
                                        <Input
                                            id="current_password"
                                            type="password"
                                            className="bg-slate-900/50 border-slate-700 text-white"
                                            {...registerPassword('current_password')}
                                        />
                                        {passwordErrors.current_password && <p className="text-red-400 text-sm">{passwordErrors.current_password.message}</p>}
                                    </div>
                                    <div className="space-y-2">
                                        <Label htmlFor="new_password" className="text-slate-300">New Password</Label>
                                        <Input
                                            id="new_password"
                                            type="password"
                                            className="bg-slate-900/50 border-slate-700 text-white"
                                            {...registerPassword('new_password')}
                                        />
                                        {passwordErrors.new_password && <p className="text-red-400 text-sm">{passwordErrors.new_password.message}</p>}
                                    </div>
                                    <div className="space-y-2">
                                        <Label htmlFor="confirm_password" className="text-slate-300">Confirm New Password</Label>
                                        <Input
                                            id="confirm_password"
                                            type="password"
                                            className="bg-slate-900/50 border-slate-700 text-white"
                                            {...registerPassword('confirm_password')}
                                        />
                                        {passwordErrors.confirm_password && <p className="text-red-400 text-sm">{passwordErrors.confirm_password.message}</p>}
                                    </div>
                                    <div className="pt-4">
                                        <Button
                                            type="submit"
                                            className="bg-blue-600 hover:bg-blue-700"
                                            disabled={isPasswordSubmitting}
                                        >
                                            {isPasswordSubmitting && <Loader2 className="mr-2 h-4 w-4 animate-spin" />}
                                            Update Password
                                        </Button>
                                    </div>
                                </form>
                            </CardContent>
                        </Card>
                    </TabsContent>
                </div>
            </Tabs>
        </div>
    );
}
