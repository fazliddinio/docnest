'use client';

import { useState } from 'react';
import { Users, Mail, Shield, Trash2, UserPlus, Loader2 } from 'lucide-react';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import { Label } from '@/components/ui/label';
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card';
import { Badge } from '@/components/ui/badge';
import { Avatar, AvatarFallback } from '@/components/ui/avatar';
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle, DialogTrigger, DialogFooter } from '@/components/ui/dialog';
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/components/ui/select';
import { useMembers, useInviteMember, useRemoveMember, useUpdateMemberRole } from '@/lib/queries';
import { useAuthStore } from '@/lib/store';
import { formatDate } from '@/lib/utils';

const roleColors: Record<string, 'default' | 'secondary' | 'destructive'> = {
    owner: 'default',
    admin: 'secondary',
    member: 'secondary',
    viewer: 'secondary',
};

export default function TeamPage() {
    const { currentOrg, user } = useAuthStore();
    const [inviteOpen, setInviteOpen] = useState(false);
    const [inviteEmail, setInviteEmail] = useState('');
    const [inviteRole, setInviteRole] = useState('member');

    const { data: members, isLoading } = useMembers(currentOrg?.id || '');
    const inviteMutation = useInviteMember(currentOrg?.id || '');
    const removeMutation = useRemoveMember(currentOrg?.id || '');
    const updateRoleMutation = useUpdateMemberRole(currentOrg?.id || '');

    const isOwnerOrAdmin = currentOrg?.role === 'owner' || currentOrg?.role === 'admin';

    const handleInvite = async () => {
        if (!inviteEmail.trim()) return;

        try {
            await inviteMutation.mutateAsync({ email: inviteEmail, role: inviteRole });
            setInviteOpen(false);
            setInviteEmail('');
            setInviteRole('member');
        } catch { }
    };

    const handleRemove = async (userId: string) => {
        if (confirm('Are you sure you want to remove this member?')) {
            await removeMutation.mutateAsync(userId);
        }
    };

    const handleRoleChange = async (userId: string, newRole: string) => {
        await updateRoleMutation.mutateAsync({ userId, role: newRole });
    };

    return (
        <div className="p-8 max-w-4xl mx-auto">
            {/* Header */}
            <div className="flex items-center justify-between mb-8">
                <div>
                    <h1 className="text-3xl font-bold text-white">Team Members</h1>
                    <p className="text-slate-400 mt-1">Manage who has access to {currentOrg?.name}</p>
                </div>
                {isOwnerOrAdmin && (
                    <Dialog open={inviteOpen} onOpenChange={setInviteOpen}>
                        <DialogTrigger asChild>
                            <Button className="bg-blue-600 hover:bg-blue-700">
                                <UserPlus className="h-4 w-4 mr-2" />
                                Invite Member
                            </Button>
                        </DialogTrigger>
                        <DialogContent className="bg-slate-900 border-slate-700">
                            <DialogHeader>
                                <DialogTitle className="text-white">Invite Team Member</DialogTitle>
                                <DialogDescription className="text-slate-400">
                                    Send an invitation to join your organization
                                </DialogDescription>
                            </DialogHeader>
                            <div className="space-y-4 py-4">
                                <div className="space-y-2">
                                    <Label className="text-slate-300">Email Address</Label>
                                    <Input
                                        placeholder="colleague@company.com"
                                        value={inviteEmail}
                                        onChange={(e) => setInviteEmail(e.target.value)}
                                        className="bg-slate-800 border-slate-700 text-white"
                                    />
                                </div>
                                <div className="space-y-2">
                                    <Label className="text-slate-300">Role</Label>
                                    <Select value={inviteRole} onValueChange={setInviteRole}>
                                        <SelectTrigger className="bg-slate-800 border-slate-700 text-white">
                                            <SelectValue />
                                        </SelectTrigger>
                                        <SelectContent className="bg-slate-800 border-slate-700">
                                            <SelectItem value="admin">Admin</SelectItem>
                                            <SelectItem value="member">Member</SelectItem>
                                            <SelectItem value="viewer">Viewer</SelectItem>
                                        </SelectContent>
                                    </Select>
                                    <p className="text-xs text-slate-500">
                                        Admin: Full access except billing. Member: Upload and search. Viewer: Read-only.
                                    </p>
                                </div>
                            </div>
                            <DialogFooter>
                                <Button variant="outline" onClick={() => setInviteOpen(false)} className="border-slate-700">
                                    Cancel
                                </Button>
                                <Button
                                    onClick={handleInvite}
                                    disabled={inviteMutation.isPending}
                                    className="bg-blue-600 hover:bg-blue-700"
                                >
                                    {inviteMutation.isPending && <Loader2 className="h-4 w-4 mr-2 animate-spin" />}
                                    Send Invitation
                                </Button>
                            </DialogFooter>
                        </DialogContent>
                    </Dialog>
                )}
            </div>

            {/* Members List */}
            <Card className="bg-slate-900/50 border-slate-800">
                <CardHeader>
                    <CardTitle className="text-white flex items-center gap-2">
                        <Users className="h-5 w-5" />
                        Members ({members?.total || 0})
                    </CardTitle>
                </CardHeader>
                <CardContent>
                    {isLoading ? (
                        <div className="flex items-center justify-center py-8">
                            <Loader2 className="h-8 w-8 animate-spin text-blue-500" />
                        </div>
                    ) : (
                        <div className="space-y-3">
                            {members?.items.map((member) => {
                                const initials = member.name
                                    ? member.name.split(' ').map((n) => n[0]).join('').toUpperCase()
                                    : member.email[0].toUpperCase();

                                const isCurrentUser = member.user_id === user?.id;
                                const isOwner = member.role === 'owner';

                                return (
                                    <div
                                        key={member.user_id}
                                        className="flex items-center gap-4 p-4 rounded-lg bg-slate-800/50 hover:bg-slate-800 transition-colors"
                                    >
                                        <Avatar className="h-10 w-10">
                                            <AvatarFallback className="bg-blue-600 text-white">
                                                {initials}
                                            </AvatarFallback>
                                        </Avatar>
                                        <div className="flex-1 min-w-0">
                                            <div className="flex items-center gap-2">
                                                <span className="text-white font-medium">
                                                    {member.name || member.email}
                                                </span>
                                                {isCurrentUser && (
                                                    <Badge variant="outline" className="text-xs">You</Badge>
                                                )}
                                            </div>
                                            <div className="flex items-center gap-2 text-sm text-slate-400">
                                                <Mail className="h-3 w-3" />
                                                {member.email}
                                            </div>
                                        </div>
                                        <div className="flex items-center gap-3">
                                            {isOwnerOrAdmin && !isOwner && !isCurrentUser ? (
                                                <Select
                                                    value={member.role}
                                                    onValueChange={(value) => handleRoleChange(member.user_id, value)}
                                                    disabled={updateRoleMutation.isPending}
                                                >
                                                    <SelectTrigger className="w-28 bg-slate-800 border-slate-700 text-white">
                                                        <SelectValue />
                                                    </SelectTrigger>
                                                    <SelectContent className="bg-slate-800 border-slate-700">
                                                        <SelectItem value="admin">Admin</SelectItem>
                                                        <SelectItem value="member">Member</SelectItem>
                                                        <SelectItem value="viewer">Viewer</SelectItem>
                                                    </SelectContent>
                                                </Select>
                                            ) : (
                                                <Badge variant={roleColors[member.role]} className="capitalize">
                                                    <Shield className="h-3 w-3 mr-1" />
                                                    {member.role}
                                                </Badge>
                                            )}
                                            {isOwnerOrAdmin && !isOwner && !isCurrentUser && (
                                                <Button
                                                    variant="ghost"
                                                    size="icon"
                                                    className="text-slate-400 hover:text-red-400"
                                                    onClick={() => handleRemove(member.user_id)}
                                                >
                                                    <Trash2 className="h-4 w-4" />
                                                </Button>
                                            )}
                                        </div>
                                    </div>
                                );
                            })}
                        </div>
                    )}
                </CardContent>
            </Card>
        </div>
    );
}
