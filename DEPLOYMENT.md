# Production Deployment Guide

## Overview

This application is designed for production deployment with industry-standard practices:

- **ASGI Server**: Gunicorn with Uvicorn workers
- **Containerization**: Multi-stage Docker builds
- **Load Balancing**: Nginx reverse proxy
- **Security**: Non-root containers, security headers, CORS configuration
- **Monitoring**: Health checks, structured logging, metrics
- **Scalability**: Multi-worker support with scheduler coordination

## Quick Start

### 1. Environment Setup
```bash
# Copy and configure production environment
cp .env.prod.example .env.prod
# Edit .env.prod with your production values

# Create log directory
mkdir -p logs
```

### 2. Docker Deployment (Recommended)
```bash
# Build and start production services
docker-compose -f docker-compose.prod.yml up -d

# Check status
docker-compose -f docker-compose.prod.yml ps
```

### 3. Manual Deployment
```bash
# Install dependencies
pip install -r requirements.txt

# Single worker (with schedulers)
uvicorn app.server:app --host 0.0.0.0 --port 8000

# Multiple workers (schedulers auto-disabled)
gunicorn app.server:app -c gunicorn.conf.py
```

## Architecture

### Service Components

1. **App Service** (`app:8000`)
   - Main API endpoints
   - Multiple workers for high throughput
   - Schedulers disabled in multi-worker mode

2. **Scheduler Service** (`scheduler:8001`)
   - Single worker dedicated to cron jobs
   - Handles alerts, reports, webhook renewals
   - Isolated from main API traffic

3. **Nginx Service** (`nginx:80/443`)
   - Load balancer and reverse proxy
   - SSL termination
   - Rate limiting and security headers

### Scheduler Coordination

The application automatically handles scheduler coordination:

- **Single Worker**: Schedulers enabled by default
- **Multiple Workers**: Schedulers automatically disabled
- **Dedicated Scheduler**: Separate service runs schedulers

## Configuration

### Environment Variables

#### Core Settings
```bash
ENVIRONMENT=production
WORKERS=4                    # Number of API workers
ENABLE_SCHEDULERS=false      # Auto-managed
ENABLE_DOCS=false           # Disable in production
LOG_LEVEL=info
```

#### Security
```bash
CORS_ALLOWED_ORIGINS=https://yourdomain.com,https://admin.yourdomain.com
TRUSTED_HOSTS=yourdomain.com,api.yourdomain.com
```

#### Database
```bash
DATABASE_URL=mysql://user:pass@host:3306/db
DB_POOL_SIZE=20
DB_MAX_OVERFLOW=30
```

#### External Services
```bash
OPENAI_API_KEY=your_key
QDRANT_URL=https://your-cluster.qdrant.tech
QDRANT_API_KEY=your_key
```

## Deployment Options

### 1. Docker Compose (Recommended)

**Pros:**
- Complete production stack
- Automatic service coordination
- Built-in load balancing
- Easy scaling

**Usage:**
```bash
docker-compose -f docker-compose.prod.yml up -d
```

### 2. Kubernetes

**Deployment:**
```yaml
apiVersion: apps/v1
kind: Deployment
metadata:
  name: support-api
spec:
  replicas: 3
  selector:
    matchLabels:
      app: support-api
  template:
    spec:
      containers:
      - name: api
        image: support-quality-intelligence:latest
        command: ["gunicorn", "app.server:app", "-c", "gunicorn.conf.py"]
        env:
        - name: WORKERS
          value: "1"
        - name: ENABLE_SCHEDULERS
          value: "false"
```

**Scheduler Deployment:**
```yaml
apiVersion: apps/v1
kind: Deployment
metadata:
  name: support-scheduler
spec:
  replicas: 1
  template:
    spec:
      containers:
      - name: scheduler
        image: support-quality-intelligence:latest
        command: ["uvicorn", "app.server:app", "--host", "0.0.0.0", "--port", "8000"]
        env:
        - name: ENABLE_SCHEDULERS
          value: "true"
```

### 3. Cloud Platforms

#### AWS ECS/Fargate
```json
{
  "family": "support-api",
  "containerDefinitions": [
    {
      "name": "api",
      "image": "your-registry/support-quality-intelligence:latest",
      "command": ["gunicorn", "app.server:app", "-c", "gunicorn.conf.py"],
      "environment": [
        {"name": "WORKERS", "value": "2"},
        {"name": "ENABLE_SCHEDULERS", "value": "false"}
      ]
    }
  ]
}
```

#### Google Cloud Run
```bash
gcloud run deploy support-api \
  --image gcr.io/your-project/support-quality-intelligence \
  --platform managed \
  --region us-central1 \
  --set-env-vars WORKERS=1,ENABLE_SCHEDULERS=true
```

## Monitoring

### Health Checks
```bash
# Application health
curl http://localhost:8000/health

# Detailed health with service status
curl http://localhost:8000/health/

# Kubernetes probes
curl http://localhost:8000/health/ready
curl http://localhost:8000/health/live
```

### Logging
```bash
# Application logs
docker-compose -f docker-compose.prod.yml logs app

# Nginx access logs
docker-compose -f docker-compose.prod.yml logs nginx

# Follow logs
docker-compose -f docker-compose.prod.yml logs -f
```

### Metrics
- Prometheus metrics available at `/metrics` (if enabled)
- Custom application metrics for RAG pipeline performance
- Request/response timing and error rates

## Security

### Production Security Features
- Non-root container execution
- Security headers (HSTS, CSP, X-Frame-Options)
- CORS configuration
- Rate limiting via Nginx
- API documentation disabled by default
- Structured logging without sensitive data

### SSL/TLS
```bash
# Add SSL certificates to nginx/ssl/
mkdir -p ssl
cp your-cert.pem ssl/cert.pem
cp your-key.pem ssl/key.pem

# Update nginx.conf to enable HTTPS
# Uncomment HTTPS server block
```

## Troubleshooting

### Common Issues

1. **Scheduler Conflicts**
   - Ensure only one instance has `ENABLE_SCHEDULERS=true`
   - Check logs for duplicate job execution

2. **Database Connections**
   - Verify connection pool settings
   - Check database connectivity from container

3. **Memory Usage**
   - Monitor worker memory consumption
   - Adjust `max_requests` in gunicorn.conf.py

4. **Performance**
   - Scale workers based on CPU cores
   - Monitor request queue length
   - Check database query performance

### Debug Commands
```bash
# Check container status
docker-compose -f docker-compose.prod.yml ps

# View application logs
docker-compose -f docker-compose.prod.yml logs app

# Execute commands in container
docker-compose -f docker-compose.prod.yml exec app bash

# Test database connection
docker-compose -f docker-compose.prod.yml exec app python -c "from app.core.connections import connection_manager; print('DB OK')"
```

## Scaling

### Horizontal Scaling
- Increase `replicas` in Kubernetes
- Add more containers in Docker Swarm
- Use cloud auto-scaling groups

### Vertical Scaling
- Increase container memory/CPU limits
- Adjust worker count based on resources
- Optimize database connection pools

### Performance Tuning
- Monitor worker utilization
- Adjust `max_requests` and `max_requests_jitter`
- Optimize database queries
- Enable response caching for read-heavy workloads
