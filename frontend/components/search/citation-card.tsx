import { FileText, ExternalLink } from 'lucide-react';
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card';
import { Badge } from '@/components/ui/badge';

interface CitationProps {
    filename: string;
    pageNumber?: number;
    score: number;
    text: string;
}

export function CitationCard({ filename, pageNumber, score, text }: CitationProps) {
    return (
        <Card className="glass-card border-l-4 border-l-blue-500 bg-slate-900/40">
            <CardHeader className="p-3 pb-0">
                <div className="flex items-center justify-between">
                    <div className="flex items-center gap-2">
                        <FileText className="h-4 w-4 text-blue-400" />
                        <span className="text-xs font-medium text-slate-300 truncate max-w-[150px]">
                            {filename}
                        </span>
                        {pageNumber && (
                            <Badge variant="secondary" className="text-[10px] h-5 bg-slate-800 text-slate-400">
                                P. {pageNumber}
                            </Badge>
                        )}
                    </div>
                    <Badge variant="outline" className="text-[10px] border-blue-500/20 text-blue-400">
                        {Math.round(score * 100)}% match
                    </Badge>
                </div>
            </CardHeader>
            <CardContent className="p-3 pt-2">
                <p className="text-xs text-slate-400 line-clamp-3 leading-relaxed">
                    &quot;{text}&quot;
                </p>
            </CardContent>
        </Card>
    );
}
