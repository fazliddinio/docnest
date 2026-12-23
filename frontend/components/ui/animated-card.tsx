'use client';

import { motion } from 'framer-motion';
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card';
import { cn } from '@/lib/utils';

interface AnimatedCardProps {
    title?: string;
    description?: string;
    children: React.ReactNode;
    className?: string;
    index?: number;
}

export function AnimatedCard({ title, description, children, className, index = 0 }: AnimatedCardProps) {
    return (
        <motion.div
            initial={{ opacity: 0, y: 20 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.3, delay: index * 0.1 }}
            whileHover={{ scale: 1.02, transition: { duration: 0.2 } }}
            className="h-full"
        >
            <Card className={cn("h-full glass hover:border-blue-500/30 transition-colors duration-300", className)}>
                {(title || description) && (
                    <CardHeader>
                        {title && <CardTitle className="text-white">{title}</CardTitle>}
                        {description && <CardDescription className="text-slate-400">{description}</CardDescription>}
                    </CardHeader>
                )}
                <CardContent className={title || description ? undefined : 'pt-6'}>
                    {children}
                </CardContent>
            </Card>
        </motion.div>
    );
}
