# High-Volume X Bot Architecture
## Scalable Solution for Thousands of Mentions per Hour

### Current Architecture Limitations

The current polling-based architecture works well for up to ~100 mentions per hour but breaks down at higher volumes due to:

1. **Rate Limits**: Even with search API (450 req/15min), recursive fetching exhausts limits quickly
2. **Polling Inefficiency**: Constant API calls even when no new mentions exist
3. **Processing Bottlenecks**: Single-threaded processing can't keep up with high volume
4. **Database Contention**: MongoDB writes become a bottleneck at scale

### Recommended High-Volume Architecture

## 1. Streaming API Implementation

Replace polling with real-time push notifications from Twitter:

```python
import tweepy
import redis
import json
from concurrent.futures import ThreadPoolExecutor

class HighVolumeXBot(tweepy.StreamingClient):
    """Streaming bot for high-volume mentions"""

    def __init__(self, bearer_token):
        super().__init__(bearer_token, wait_on_rate_limit=True)

        # Redis for queue management
        self.redis_client = redis.Redis(
            host='localhost',
            port=6379,
            decode_responses=True
        )

        # Thread pool for parallel processing
        self.executor = ThreadPoolExecutor(max_workers=20)

    def setup_stream_rules(self):
        """Configure filtered stream for mentions"""
        # Remove existing rules
        existing_rules = self.get_rules()
        if existing_rules.data:
            rule_ids = [rule.id for rule in existing_rules.data]
            self.delete_rules(rule_ids)

        # Add mention filtering rule
        rule = tweepy.StreamRule(
            value="@SignifyNews -is:retweet",
            tag="mentions"
        )
        self.add_rules(rule)

    def on_tweet(self, tweet):
        """Handle incoming tweets in real-time"""
        # Push to Redis queue for async processing
        self.redis_client.lpush(
            'mention_queue',
            json.dumps({
                'tweet_id': str(tweet.id),
                'text': tweet.text,
                'author_id': str(tweet.author_id),
                'created_at': str(tweet.created_at),
                'data': tweet.data
            })
        )

        # Submit to thread pool for immediate processing
        self.executor.submit(self.process_mention, tweet)

    def process_mention(self, tweet):
        """Process mention in separate thread"""
        try:
            # Your processing logic here
            pass
        except Exception as e:
            logger.error(f"Error processing tweet {tweet.id}: {e}")
            # Push to error queue for retry
            self.redis_client.lpush('error_queue', str(tweet.id))

    def run_stream(self):
        """Start streaming with all expansions"""
        self.filter(
            tweet_fields=['referenced_tweets', 'author_id', 'created_at',
                         'conversation_id', 'attachments', 'entities'],
            expansions=['author_id', 'referenced_tweets.id',
                       'attachments.media_keys'],
            media_fields=['url', 'type', 'variants'],
            user_fields=['username', 'name', 'verified']
        )
```

## 2. Queue-Based Processing Architecture

Implement distributed processing with Redis and worker pools:

```python
import asyncio
from dataclasses import dataclass
from typing import List, Optional
import aioredis

@dataclass
class RateLimiter:
    """Token bucket rate limiter for API calls"""
    capacity: int = 450  # Max requests per window
    refill_rate: float = 30  # Requests per minute

    async def acquire(self):
        """Wait for available token"""
        # Implementation using Redis for distributed rate limiting
        pass

class MentionWorker:
    """Worker for processing mentions from queue"""

    def __init__(self, worker_id: int):
        self.worker_id = worker_id
        self.redis = None
        self.rate_limiter = RateLimiter()
        self.mongo_client = None

    async def connect(self):
        """Initialize connections"""
        self.redis = await aioredis.create_redis_pool(
            'redis://localhost:6379'
        )
        self.mongo_client = AsyncIOMotorClient(os.getenv('MONGODB_URI'))

    async def run(self):
        """Main worker loop"""
        await self.connect()

        while True:
            try:
                # Pop from queue (blocking)
                mention_json = await self.redis.brpop('mention_queue', timeout=5)

                if not mention_json:
                    continue

                mention = json.loads(mention_json[1])

                # Rate limit check
                await self.rate_limiter.acquire()

                # Process mention
                await self.process_mention(mention)

            except Exception as e:
                logger.error(f"Worker {self.worker_id} error: {e}")
                await asyncio.sleep(1)

    async def process_mention(self, mention: dict):
        """Process individual mention with retry logic"""
        try:
            # Fetch related tweets if needed
            related_tweets = await self.fetch_related_tweets_batch(
                mention.get('embedded_urls', [])
            )

            # Create pipeline document
            document = self.build_document(mention, related_tweets)

            # Insert to MongoDB
            await self.mongo_client.signify_fcg.pipeline.insert_one(document)

            # Update metrics
            await self.redis.hincrby('metrics', 'processed', 1)

        except Exception as e:
            # Push to retry queue
            await self.redis.lpush('retry_queue', json.dumps(mention))
            logger.error(f"Failed to process mention {mention['tweet_id']}: {e}")
```

## 3. Deployment Architecture

### Docker Compose Configuration

```yaml
version: '3.8'

services:
  # Redis for queue management
  redis:
    image: redis:7-alpine
    ports:
      - "6379:6379"
    volumes:
      - redis_data:/data
    command: redis-server --appendonly yes

  # Stream collector (single instance)
  stream_collector:
    build: .
    command: python stream_collector.py
    environment:
      - X_BEARER_TOKEN=${X_BEARER_TOKEN}
      - REDIS_URL=redis://redis:6379
    depends_on:
      - redis
    restart: unless-stopped

  # Worker pool (scalable)
  workers:
    build: .
    command: python mention_worker.py
    environment:
      - MONGODB_URI=${MONGODB_URI}
      - REDIS_URL=redis://redis:6379
      - X_BEARER_TOKEN=${X_BEARER_TOKEN}
    depends_on:
      - redis
    deploy:
      replicas: 10  # Scale as needed
    restart: unless-stopped

  # Monitoring
  monitor:
    build: .
    command: python monitor.py
    ports:
      - "8080:8080"
    environment:
      - REDIS_URL=redis://redis:6379
    depends_on:
      - redis

volumes:
  redis_data:
```

### Kubernetes Deployment (for production)

```yaml
apiVersion: apps/v1
kind: Deployment
metadata:
  name: x-bot-workers
spec:
  replicas: 20  # Scale based on load
  selector:
    matchLabels:
      app: x-bot-worker
  template:
    metadata:
      labels:
        app: x-bot-worker
    spec:
      containers:
      - name: worker
        image: signify/x-bot-worker:latest
        resources:
          requests:
            memory: "256Mi"
            cpu: "250m"
          limits:
            memory: "512Mi"
            cpu: "500m"
        env:
        - name: WORKER_MODE
          value: "high_volume"
---
apiVersion: autoscaling/v2
kind: HorizontalPodAutoscaler
metadata:
  name: x-bot-worker-hpa
spec:
  scaleTargetRef:
    apiVersion: apps/v1
    kind: Deployment
    name: x-bot-workers
  minReplicas: 5
  maxReplicas: 100
  metrics:
  - type: Resource
    resource:
      name: cpu
      target:
        type: Utilization
        averageUtilization: 70
```

## 4. Monitoring & Observability

### Metrics Collection

```python
class MetricsCollector:
    """Prometheus metrics for monitoring"""

    def __init__(self):
        self.mentions_received = Counter(
            'xbot_mentions_received_total',
            'Total mentions received from stream'
        )
        self.mentions_processed = Counter(
            'xbot_mentions_processed_total',
            'Total mentions successfully processed'
        )
        self.processing_duration = Histogram(
            'xbot_processing_duration_seconds',
            'Time taken to process mention'
        )
        self.queue_size = Gauge(
            'xbot_queue_size',
            'Current size of mention queue'
        )
        self.rate_limit_hits = Counter(
            'xbot_rate_limit_hits_total',
            'Number of rate limit hits'
        )
```

### Grafana Dashboard Configuration

```json
{
  "dashboard": {
    "title": "X Bot High Volume Monitoring",
    "panels": [
      {
        "title": "Mentions Per Minute",
        "targets": [
          {
            "expr": "rate(xbot_mentions_received_total[1m])"
          }
        ]
      },
      {
        "title": "Processing Lag",
        "targets": [
          {
            "expr": "xbot_queue_size / rate(xbot_mentions_processed_total[1m])"
          }
        ]
      },
      {
        "title": "Worker Performance",
        "targets": [
          {
            "expr": "histogram_quantile(0.95, xbot_processing_duration_seconds)"
          }
        ]
      }
    ]
  }
}
```

## 5. Cost Optimization

### API Usage Optimization

1. **Batch Operations**: Fetch up to 100 tweets per API call
2. **Caching**: Redis cache for frequently accessed tweets
3. **Smart Filtering**: Process high-value mentions first
4. **Deduplication**: Prevent processing same mention multiple times

### Database Optimization

```python
# MongoDB sharding configuration
db.adminCommand({
    shardCollection: "signify_fcg.pipeline",
    key: { session_id: "hashed" }
})

# Indexes for performance
db.pipeline.createIndex({ "mention_tweet_id": 1 }, { unique: true })
db.pipeline.createIndex({ "processing_status": 1, "locked": 1 })
db.pipeline.createIndex({ "created_at": -1 })
```

## 6. Migration Path

### Phase 1: Current Fix (Immediate)
- Switch from `get_users_mentions` to `search_recent_tweets` ✅
- Add smart rate limiting and backoff ✅
- **Capacity**: ~100 mentions/hour

### Phase 2: Queue Implementation (1-2 weeks)
- Add Redis queue between collection and processing
- Implement worker pool (5-10 workers)
- **Capacity**: ~500 mentions/hour

### Phase 3: Streaming API (2-4 weeks)
- Replace polling with streaming
- Full queue-based architecture
- **Capacity**: ~5,000 mentions/hour

### Phase 4: Full Scale (1-2 months)
- Kubernetes deployment
- Auto-scaling workers
- Distributed rate limiting
- **Capacity**: 10,000+ mentions/hour

## 7. Estimated Infrastructure Costs

| Volume | Architecture | Monthly Cost |
|--------|-------------|--------------|
| < 100/hour | Current (Polling) | $5 (single EC2 t2.micro) |
| 100-500/hour | Queue + Workers | $50 (Redis + 5 workers) |
| 500-5000/hour | Streaming + Workers | $200 (Redis + 20 workers) |
| 5000+/hour | Kubernetes Cluster | $500+ (EKS + auto-scaling) |

## 8. Implementation Checklist

- [ ] Set up Redis for queue management
- [ ] Implement streaming client
- [ ] Create worker pool architecture
- [ ] Set up monitoring (Prometheus/Grafana)
- [ ] Implement distributed rate limiting
- [ ] Create auto-scaling configuration
- [ ] Set up error handling and retry logic
- [ ] Implement priority queue for VIP users
- [ ] Add circuit breakers for external APIs
- [ ] Create backup polling for stream failures

## 9. Emergency Fallback

If streaming fails, fall back to enhanced polling:

```python
class FallbackPoller:
    """Emergency fallback when streaming is down"""

    async def emergency_poll(self):
        """Use multiple API endpoints for redundancy"""
        results = []

        # Try search API first
        try:
            results.extend(await self.search_mentions())
        except:
            pass

        # Try mentions timeline as backup
        try:
            results.extend(await self.get_mentions_timeline())
        except:
            pass

        # Deduplicate and process
        unique_mentions = self.deduplicate(results)
        return unique_mentions
```

## Contact

For questions about high-volume implementation:
- Review Signify_2_0 patterns for proven approaches
- Test streaming API in development first
- Monitor costs carefully as you scale