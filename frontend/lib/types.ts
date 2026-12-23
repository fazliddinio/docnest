// User types
export interface User {
    id: string;
    email: string;
    name: string | null;
    is_active: boolean;
    email_verified: boolean;
    created_at: string;
    updated_at: string;
}

export interface UserUpdate {
    name: string;
    email?: string; // Not editable but might be sent
}

export interface PasswordChange {
    current_password: string;
    new_password: string;
}

export interface Organization {
    id: string;
    name: string;
    slug: string;
    role: 'owner' | 'admin' | 'member' | 'viewer';
    member_count?: number;
    document_count?: number;
    created_at: string;
    updated_at: string;
}

export interface OrganizationStats {
    document_count: number;
    storage_used_bytes: number;
    member_count: number;
    recent_documents: number;
}

export interface AuthTokens {
    access_token: string;
    refresh_token: string;
    expires_in: number;
}

export interface AuthResponse {
    user: User;
    organization: Organization;
    tokens: AuthTokens;
}

export interface LoginResponse {
    user: User;
    tokens: AuthTokens;
}

export interface MeResponse {
    user: User;
    organizations: Organization[];
}

// Document types
export type DocStatus = 'uploaded' | 'parsing' | 'parsed' | 'indexing' | 'indexed' | 'failed';
export type DocCategory = 'contract' | 'policy' | 'report' | 'manual' | 'presentation' | 'spreadsheet' | 'other';

export interface UploadedBy {
    id: string;
    name: string | null;
    email?: string | null;
}

export interface Document {
    id: string;
    filename: string;
    original_filename: string;
    size_bytes: number;
    page_count: number | null;
    status: DocStatus;
    category: DocCategory | null;
    mime_type: string;
    uploaded_by: UploadedBy | null;
    error_message?: string | null;
    created_at: string;
    updated_at: string;
}

export interface ContentPreview {
    first_page_text: string | null;
    page_count: number;
}

export interface ProcessingEvent {
    status: string;
    timestamp: string;
    chunk_count?: number | null;
}

export interface DocumentDetail extends Document {
    metadata?: Record<string, unknown>;
    processing_timeline?: ProcessingEvent[];
    content_preview?: ContentPreview | null;
}

export interface DocumentListItem {
    id: string;
    filename: string;
    size_bytes: number;
    page_count: number | null;
    status: DocStatus;
    category: DocCategory | null;
    uploaded_by: UploadedBy | null;
    created_at: string;
    indexed_at: string | null;
}

// Search types
export type SearchMode = 'semantic' | 'keyword' | 'hybrid';

export interface SearchResult {
    chunk_id: string;
    score: number;
    document: {
        id: string;
        filename: string;
        category: string | null;
    };
    page_number: number | null;
    section_heading: string | null;
    text: string | null;
    is_table: boolean;
    highlighted_text: string | null;
}

export interface SearchResponse {
    results: SearchResult[];
    total_results: number;
    search_mode: SearchMode;
    latency_ms: number;
}

// RAG types
export interface Citation {
    chunk_id: string;
    document: {
        id: string;
        filename: string;
    };
    page_number: number | null;
    section_heading: string | null;
    snippet: string;
    relevance_score: number;
}

export interface RAGResponse {
    answer: string;
    citations: Citation[];
    metadata: {
        chunks_retrieved: number;
        chunks_used: number;
        model: string;
        tokens_in: number | null;
        tokens_out: number | null;
        latency_ms: number;
        cost_usd: number | null;
    };
}

// Member types
export interface Member {
    user_id: string;
    email: string;
    name: string | null;
    role: 'owner' | 'admin' | 'member' | 'viewer';
    joined_at: string;
    invited_by: string | null;
}

// API response wrapper
export interface ApiResponse<T> {
    success: boolean;
    data: T;
    meta: {
        timestamp: string;
        request_id?: string;
    };
}

export interface PaginatedResponse<T> {
    items: T[];
    total: number;
    page: number;
    page_size: number;
}

export interface ApiError {
    success: false;
    error: {
        code: string;
        message: string;
        details?: Record<string, unknown>;
    };
}
