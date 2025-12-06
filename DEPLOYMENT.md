# DocNest Production Deployment Guide

## Prerequisites

- Docker and Docker Compose installed
- Domain name configured (optional, for production)
- SSL certificates (for HTTPS)
- Environment variables configured

## Quick Start

### 1. Environment Setup

Create a `.env.production` file:

```bash
# Database
POSTGRES_DB=docnest
POSTGRES_USER=docnest
POSTGRES_PASSWORD=<strong-password>

# Redis
REDIS_PASSWORD=<strong-password>

# MinIO
MINIO_ROOT_USER=<username>
MINIO_ROOT_PASSWORD=<strong-password>

# JWT
JWT_SECRET_KEY=<generate-strong-secret>

# OpenAI
OPENAI_API_KEY=<your-api-key>

# Frontend
NEXT_PUBLIC_API_URL=https://api.yourdomain.com/api/v1
```

### 2. Start Services

```bash
# Start core services
docker-compose -f docker-compose.prod.yml up -d

# Start monitoring (optional)
docker-compose -f docker-compose.monitoring.yml up -d
```

### 3. Run Migrations

```bash
docker-compose -f docker-compose.prod.yml exec backend \
  poetry run alembic upgrade head
```

### 4. Verify Deployment

```bash
# Check health
curl http://localhost/health

# Check metrics
curl http://localhost/metrics
```

## Production Checklist

### Security
- [ ] Change all default passwords
- [ ] Use strong JWT secret key
- [ ] Enable HTTPS with SSL certificates
- [ ] Configure firewall rules
- [ ] Set up rate limiting
- [ ] Enable audit logging
- [ ] Configure CORS properly
- [ ] Set up secrets management (Vault, AWS Secrets Manager)

### Monitoring
- [ ] Set up Prometheus metrics collection
- [ ] Configure Grafana dashboards
- [ ] Set up alerting rules
- [ ] Configure log aggregation (Loki)
- [ ] Set up uptime monitoring
- [ ] Configure error tracking (Sentry)

### Backup
- [ ] Set up PostgreSQL backups
- [ ] Configure MinIO backup
- [ ] Set up Qdrant backup
- [ ] Test restore procedures
- [ ] Schedule automated backups

### Scaling
- [ ] Configure load balancer
- [ ] Set up multiple Celery workers
- [ ] Configure database connection pooling
- [ ] Set up Redis cluster (if needed)
- [ ] Configure Qdrant clustering

### Performance
- [ ] Enable database query caching
- [ ] Configure CDN for static assets
- [ ] Set up Redis caching
- [ ] Optimize database indexes
- [ ] Configure connection pooling

## Environment-Specific Configurations

### Development
```bash
docker-compose up -d
```

### Staging
```bash
docker-compose -f docker-compose.prod.yml up -d
# Use staging environment variables
```

### Production
```bash
# Use production docker-compose
docker-compose -f docker-compose.prod.yml up -d

# With monitoring
docker-compose -f docker-compose.prod.yml -f docker-compose.monitoring.yml up -d
```

## Health Checks

All services include health checks:

- Backend: `http://localhost:8000/health`
- Frontend: `http://localhost:3000`
- PostgreSQL: Automatic via healthcheck
- Redis: Automatic via healthcheck
- Qdrant: `http://localhost:6333/health`
- MinIO: `http://localhost:9000/minio/health/live`

## Monitoring Endpoints

- Prometheus: `http://localhost:9090`
- Grafana: `http://localhost:3001` (admin/admin)
- Metrics: `http://localhost:8000/metrics`

## Troubleshooting

### Check Logs
```bash
docker-compose -f docker-compose.prod.yml logs -f backend
docker-compose -f docker-compose.prod.yml logs -f celery-worker
```

### Restart Services
```bash
docker-compose -f docker-compose.prod.yml restart backend
```

### Database Issues
```bash
# Connect to database
docker-compose -f docker-compose.prod.yml exec postgres psql -U docnest -d docnest

# Run migrations manually
docker-compose -f docker-compose.prod.yml exec backend poetry run alembic upgrade head
```

## Scaling

### Horizontal Scaling

1. **Backend API**: Add more backend instances behind load balancer
2. **Celery Workers**: Increase `--concurrency` or add more worker instances
3. **Database**: Use read replicas for read-heavy workloads
4. **Redis**: Use Redis Cluster for high availability

### Vertical Scaling

1. Increase container resources in docker-compose
2. Tune database connection pool sizes
3. Adjust Celery worker concurrency

## Backup and Restore

### Backup
```bash
# PostgreSQL
docker-compose -f docker-compose.prod.yml exec postgres \
  pg_dump -U docnest docnest > backup.sql

# MinIO (use mc client)
docker run --rm -v $(pwd):/data minio/mc \
  mirror myminio/docnest-documents /data/backup
```

### Restore
```bash
# PostgreSQL
docker-compose -f docker-compose.prod.yml exec -T postgres \
  psql -U docnest docnest < backup.sql
```

## Security Hardening

1. **Network Isolation**: Use Docker networks to isolate services
2. **Secrets Management**: Use Docker secrets or external secret management
3. **SSL/TLS**: Configure nginx with SSL certificates
4. **Firewall**: Restrict access to necessary ports only
5. **Updates**: Regularly update base images and dependencies

## Performance Tuning

1. **Database**: Tune PostgreSQL settings (shared_buffers, work_mem, etc.)
2. **Redis**: Configure memory limits and eviction policies
3. **Qdrant**: Tune collection parameters for your use case
4. **Celery**: Adjust worker concurrency based on workload

## Support

For issues or questions:
- Check logs: `docker-compose logs`
- Review health endpoints
- Check monitoring dashboards
- Review error tracking (Sentry)

