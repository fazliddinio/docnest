import { Badge } from "@/components/ui/badge"
import { cn } from "@/lib/utils"
import { Loader2, CheckCircle2, AlertCircle, FileText } from "lucide-react"

type Status = "uploaded" | "parsing" | "parsed" | "indexing" | "indexed" | "failed"

interface StatusBadgeProps {
    status: Status
    className?: string
}

export function StatusBadge({ status, className }: StatusBadgeProps) {
    const styles = {
        uploaded: "bg-slate-500/10 text-slate-500 border-slate-500/20",
        parsing: "bg-blue-500/10 text-blue-500 border-blue-500/20",
        parsed: "bg-purple-500/10 text-purple-500 border-purple-500/20",
        indexing: "bg-orange-500/10 text-orange-500 border-orange-500/20",
        indexed: "bg-green-500/10 text-green-500 border-green-500/20",
        failed: "bg-red-500/10 text-red-500 border-red-500/20",
    }

    const icons = {
        uploaded: FileText,
        parsing: Loader2,
        parsed: CheckCircle2,
        indexing: Loader2,
        indexed: CheckCircle2,
        failed: AlertCircle,
    }

    const labels = {
        uploaded: "Uploaded",
        parsing: "Parsing...",
        parsed: "Parsed",
        indexing: "Indexing...",
        indexed: "Indexed",
        failed: "Failed",
    }

    const Icon = icons[status]

    return (
        <Badge
            variant="outline"
            className={cn("gap-1.5 py-1 px-2.5 rounded-full border shadow-sm", styles[status], className)}
        >
            <Icon className={cn("h-3.5 w-3.5", (status === "parsing" || status === "indexing") && "animate-spin")} />
            {labels[status]}
        </Badge>
    )
}
