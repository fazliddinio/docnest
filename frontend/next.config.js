/** @type {import('next').NextConfig} */
const nextConfig = {
    reactStrictMode: true,
    // API traffic goes through Next.js Route Handlers (/api/proxy, /api/auth/*).
    // Do NOT add a blanket /api rewrite to the FastAPI backend — it breaks the BFF
    // by forwarding /api/proxy/... to /api/v1/proxy/... (404 on the backend).
};

module.exports = nextConfig;
