'use client';

import { useEffect, useState } from 'react';
import { useRouter, usePathname } from 'next/navigation';
import Link from 'next/link';
import {
    LayoutDashboard,
    FileText,
    Search,
    Settings,
    Users,
    LogOut,
    Menu,
    ChevronLeft,
    Sparkles,
    CreditCard,
} from 'lucide-react';
import { Button } from '@/components/ui/button';
import { Avatar, AvatarFallback } from '@/components/ui/avatar';
import { useAuthStore } from '@/lib/store';
import { cn } from '@/lib/utils';
import { OrgSelector } from '@/components/dashboard/org-selector';

const navItems = [
    { href: '/dashboard', label: 'Overview', icon: LayoutDashboard },
    { href: '/dashboard/documents', label: 'Documents', icon: FileText },
    { href: '/dashboard/search', label: 'Search', icon: Search },
    { href: '/dashboard/ask', label: 'Ask AI', icon: Sparkles },
    { href: '/dashboard/team', label: 'Team', icon: Users },
    { href: '/dashboard/billing', label: 'Usage', icon: CreditCard },
    { href: '/dashboard/settings', label: 'Settings', icon: Settings },
];

export default function DashboardLayout({ children }: { children: React.ReactNode }) {
    const router = useRouter();
    const pathname = usePathname();
    const { user, currentOrg, isAuthenticated, logout, _hasRehydrated } = useAuthStore();
    // Sidebar is collapsed by default on mobile (lg breakpoint = 1024px).
    const [isSidebarOpen, setIsSidebarOpen] = useState(() => {
        if (typeof window === 'undefined') return true;
        return window.innerWidth >= 1024;
    });

    // Auto-close sidebar on route change for mobile users.
    useEffect(() => {
        if (typeof window !== 'undefined' && window.innerWidth < 1024) {
            setIsSidebarOpen(false);
        }
    }, [pathname]);

    useEffect(() => {
        if (_hasRehydrated && !isAuthenticated) {
            router.push('/login');
        }
    }, [isAuthenticated, _hasRehydrated, router]);

    if (!_hasRehydrated) {
        return (
            <div className="min-h-screen bg-background flex items-center justify-center">
                <div className="animate-spin rounded-full h-8 w-8 border-b-2 border-primary/50 border-t-2 border-transparent"></div>
            </div>
        );
    }

    if (!isAuthenticated || !user) {
        return null;
    }

    const handleLogout = () => {
        logout();
        router.push('/login');
    };

    const initials = user.name
        ? user.name.split(' ').map((n) => n[0]).join('').toUpperCase()
        : user.email[0].toUpperCase();

    return (
        <div className="min-h-screen bg-transparent text-foreground flex overflow-hidden">
            {/* Mobile Sidebar Overlay */}
            <div
                className={cn(
                    "fixed inset-0 bg-black/60 backdrop-blur-sm z-40 lg:hidden transition-opacity duration-300",
                    isSidebarOpen ? "opacity-100" : "opacity-0 pointer-events-none"
                )}
                onClick={() => setIsSidebarOpen(false)}
            />

            {/* Sidebar */}
            <aside
                className={cn(
                    "fixed lg:static inset-y-0 left-0 z-50 w-72 h-screen glass border-r border-white/5 transition-all duration-300 ease-in-out flex flex-col",
                    !isSidebarOpen && "-translate-x-full lg:translate-x-0 lg:w-20"
                )}
            >
                {/* Logo */}
                <div className={cn(
                    "h-20 flex items-center gap-4 px-6 border-b border-white/5 bg-gradient-to-r from-white/5 to-transparent",
                    !isSidebarOpen && "px-0 justify-center"
                )}>
                    <div className="relative group">
                        <div className="absolute -inset-1 bg-gradient-to-r from-blue-600 to-cyan-600 rounded-lg blur opacity-40 group-hover:opacity-75 transition duration-500"></div>
                        <div className="relative h-10 w-10 rounded-xl bg-slate-900 flex items-center justify-center border border-white/10 ring-1 ring-white/5">
                            <Sparkles className="h-5 w-5 text-blue-400" />
                        </div>
                    </div>

                    <span className={cn(
                        "text-xl font-bold bg-clip-text text-transparent bg-gradient-to-r from-white via-blue-100 to-slate-300 transition-opacity duration-300",
                        !isSidebarOpen && "hidden"
                    )}>
                        DocNest
                    </span>
                </div>

                {/* Org Selector */}
                <div className={cn(
                    "p-4 transition-all duration-300",
                    !isSidebarOpen && "opacity-0 invisible h-0 p-0"
                )}>
                    <OrgSelector />
                </div>

                {/* Navigation */}
                <nav className="flex-1 px-4 py-6 space-y-2 overflow-y-auto custom-scrollbar">
                    {navItems.map((item) => {
                        const isActive = item.href === '/dashboard'
                            ? pathname === '/dashboard'
                            : pathname.startsWith(item.href);

                        const Icon = item.icon;

                        return (
                            <Link key={item.href} href={item.href}>
                                <div
                                    className={cn(
                                        'group relative flex items-center gap-3 px-3 py-3 rounded-xl text-base font-medium transition-all duration-300',
                                        isActive
                                            ? 'bg-gradient-to-r from-blue-600/20 to-cyan-600/20 text-blue-100 border border-white/5 shadow-inner'
                                            : 'text-slate-400 hover:text-white hover:bg-white/5',
                                        !isSidebarOpen && "justify-center px-0 bg-transparent border-0"
                                    )}
                                >
                                    {isActive && (
                                        <div className="absolute left-0 w-1 h-6 bg-blue-500 rounded-r-full shadow-[0_0_10px_rgba(59,130,246,0.5)]" />
                                    )}

                                    <Icon className={cn(
                                        "h-5 w-5 transition-transform duration-300 group-hover:scale-110",
                                        isActive ? "text-blue-400" : "text-slate-500 group-hover:text-blue-300"
                                    )} />

                                    <span className={cn(
                                        "transition-all duration-300",
                                        !isSidebarOpen && "hidden w-0"
                                    )}>
                                        {item.label}
                                    </span>

                                    {!isSidebarOpen && (
                                        <div className="absolute left-full ml-4 px-2 py-1 bg-slate-900 border border-white/10 rounded text-xs text-white whitespace-nowrap opacity-0 group-hover:opacity-100 transition-opacity z-50 pointer-events-none">
                                            {item.label}
                                        </div>
                                    )}
                                </div>
                            </Link>
                        );
                    })}
                </nav>

                {/* User section */}
                <div className="p-4 border-t border-white/5 bg-slate-900/30">
                    <div className={cn(
                        "flex items-center gap-3 transition-all duration-300",
                        !isSidebarOpen && "justify-center"
                    )}>
                        <Avatar className="h-10 w-10 ring-2 ring-white/10 shadow-lg shadow-black/50 cursor-pointer hover:ring-blue-500/50 transition-all">
                            <AvatarFallback className="bg-gradient-to-br from-indigo-500 to-purple-600 text-white font-bold text-sm">
                                {initials}
                            </AvatarFallback>
                        </Avatar>

                        <div className={cn(
                            "flex-1 min-w-0 transition-all duration-300",
                            !isSidebarOpen && "hidden w-0"
                        )}>
                            <p className="text-sm font-semibold text-white truncate">{user.name || 'User'}</p>
                            <p className="text-xs text-slate-400 truncate">{user.email}</p>
                        </div>

                        <div className={cn(!isSidebarOpen && "hidden")}>
                            <Button
                                variant="ghost"
                                size="icon"
                                onClick={handleLogout}
                                aria-label="Sign out"
                                title="Sign out"
                                className="h-8 w-8 text-slate-400 hover:text-white hover:bg-white/10 rounded-full"
                            >
                                <LogOut className="h-4 w-4" />
                            </Button>
                        </div>
                    </div>
                </div>
            </aside>

            {/* Toggle Sidebar Button (Desktop) */}
            <div className="hidden lg:block fixed bottom-24 left-[17.25rem] z-50 transition-transform duration-300"
                style={{ transform: isSidebarOpen ? 'translateX(0)' : 'translateX(-13rem)' }}>
                <Button
                    variant="ghost"
                    size="icon"
                    onClick={() => setIsSidebarOpen(!isSidebarOpen)}
                    aria-label={isSidebarOpen ? 'Collapse sidebar' : 'Expand sidebar'}
                    title={isSidebarOpen ? 'Collapse sidebar' : 'Expand sidebar'}
                    className="h-6 w-6 rounded-full bg-slate-900/80 border border-white/10 text-slate-400 hover:text-white shadow-lg backdrop-blur"
                >
                    <ChevronLeft className={cn("h-3 w-3 transition-transform", !isSidebarOpen && "rotate-180")} />
                </Button>
            </div>

            {/* Main Content Area */}
            <main id="main-content" className="flex-1 min-w-0 relative h-screen overflow-y-auto custom-scrollbar bg-dots-pattern">
                {/* Mobile Header */}
                <div className="lg:hidden h-16 flex items-center justify-between px-4 border-b border-white/5 bg-slate-900/80 backdrop-blur-xl sticky top-0 z-30">
                    <div className="flex items-center gap-3">
                        <Button
                            variant="ghost"
                            size="icon"
                            aria-label="Open navigation menu"
                            onClick={() => setIsSidebarOpen(true)}
                        >
                            <Menu className="h-6 w-6 text-slate-200" />
                        </Button>
                        <span className="font-bold text-white tracking-wide">DocNest</span>
                    </div>
                    <Avatar className="h-8 w-8">
                        <AvatarFallback className="bg-blue-600 text-xs">{initials}</AvatarFallback>
                    </Avatar>
                </div>

                <div className="p-6 lg:p-10 max-w-7xl mx-auto animate-fade-in pb-20">
                    {children}
                </div>
            </main>
        </div>
    );
}
