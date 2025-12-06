'use client';

import { Check, ChevronsUpDown, Building2, PlusCircle } from 'lucide-react';
import { cn } from '@/lib/utils';
import { Button } from '@/components/ui/button';
import {
    DropdownMenu,
    DropdownMenuContent,
    DropdownMenuGroup,
    DropdownMenuItem,
    DropdownMenuLabel,
    DropdownMenuSeparator,
    DropdownMenuTrigger,
} from '@/components/ui/dropdown-menu';
import { useAuthStore } from '@/lib/store';
import { Avatar, AvatarFallback } from '@/components/ui/avatar';

export function OrgSelector() {
    const { currentOrg, organizations, setCurrentOrg } = useAuthStore();

    if (!currentOrg) return null;

    return (
        <DropdownMenu>
            <DropdownMenuTrigger asChild>
                <Button
                    variant="outline"
                    role="combobox"
                    aria-label="Select organization"
                    className="w-full justify-between bg-slate-900/50 border-white/10 text-white hover:bg-slate-800 hover:text-white"
                >
                    <div className="flex items-center gap-2 truncate">
                        <Avatar className="h-5 w-5 rounded-sm">
                            <AvatarFallback className="bg-primary text-[10px] rounded-sm text-white">
                                {currentOrg.name[0].toUpperCase()}
                            </AvatarFallback>
                        </Avatar>
                        <span className="truncate">{currentOrg.name}</span>
                    </div>
                    <ChevronsUpDown className="ml-auto h-4 w-4 opacity-50" />
                </Button>
            </DropdownMenuTrigger>
            <DropdownMenuContent className="w-[200px] bg-slate-900 border-slate-800 text-slate-200">
                <DropdownMenuLabel className="text-xs text-slate-500">
                    Organizations
                </DropdownMenuLabel>
                <DropdownMenuGroup>
                    {organizations.map((org) => (
                        <DropdownMenuItem
                            key={org.id}
                            onSelect={() => setCurrentOrg(org)}
                            className="text-sm focus:bg-slate-800 focus:text-white cursor-pointer"
                        >
                            <Avatar className="mr-2 h-5 w-5 rounded-sm">
                                <AvatarFallback className="bg-slate-800 text-[10px] rounded-sm text-slate-400">
                                    {org.name[0].toUpperCase()}
                                </AvatarFallback>
                            </Avatar>
                            {org.name}
                            <Check
                                className={cn(
                                    'ml-auto h-4 w-4',
                                    currentOrg.id === org.id
                                        ? 'opacity-100'
                                        : 'opacity-0'
                                )}
                            />
                        </DropdownMenuItem>
                    ))}
                </DropdownMenuGroup>
                <DropdownMenuSeparator className="bg-slate-800" />
                <DropdownMenuItem className="text-sm focus:bg-slate-800 focus:text-white cursor-pointer">
                    <PlusCircle className="mr-2 h-4 w-4" />
                    Create Organization
                </DropdownMenuItem>
            </DropdownMenuContent>
        </DropdownMenu>
    );
}
