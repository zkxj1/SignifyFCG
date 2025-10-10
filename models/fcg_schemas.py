#!/usr/bin/env python3
"""
FCG (Fact Check Gemini) MongoDB Schemas
Simplified single-collection architecture for Signify FCG
"""

from typing import Dict, List, Optional, Any
from datetime import datetime
from enum import Enum
from dataclasses import dataclass, field, asdict


class ProcessingStatus(str, Enum):
    """Document processing status in the pipeline"""
    NEW = "new"
    PROCESSING = "processing"
    COMPLETED = "completed"
    ERROR = "error"
    PENDING_RETRY = "pending_retry"  # Waiting for retry after transient error
    PUBLISHED = "published"


class VerificationStatus(str, Enum):
    """Claim verification outcomes"""
    VERIFIED = "verified"
    FALSE = "false"
    MISLEADING = "misleading"
    UNVERIFIABLE = "unverifiable"
    MIXED = "mixed"


class ConfidenceLevel(str, Enum):
    """Assessment confidence levels"""
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"


@dataclass
class Claim:
    """Individual claim structure"""
    claim_id: str
    claim_text: str
    claim_type: str  # factual, statistical, quote, opinion, etc.
    verification_status: VerificationStatus
    confidence_score: float  # 0.0 - 1.0
    credibility_score: int  # 0 - 100
    sources: List[Dict[str, Any]] = field(default_factory=list)
    red_flags: List[Dict[str, Any]] = field(default_factory=list)
    context: Optional[str] = None

    def to_dict(self) -> Dict:
        """Convert to MongoDB-compatible dict"""
        data = asdict(self)
        data['verification_status'] = self.verification_status.value
        return data


@dataclass
class Stories:
    """Stories object containing verified claims (replaces AG1+AG2 output)"""
    claims: List[Claim]
    total_claims_extracted: int
    total_claims_verified: int
    processing_metadata: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict:
        """Convert to MongoDB-compatible dict"""
        return {
            'claims': [claim.to_dict() for claim in self.claims],
            'total_claims_extracted': self.total_claims_extracted,
            'total_claims_verified': self.total_claims_verified,
            'processing_metadata': self.processing_metadata
        }


@dataclass
class Assessment:
    """Assessment object containing final verdict (replaces AG3+AG4 output)"""
    factuality_score: int  # 0-100
    credibility_score: int  # 0-100
    red_flag_count: int
    primary_verdict: str  # Verified, False, Misleading, Unverifiable
    brief_summary: str  # Max 260 chars for X/Twitter
    detailed_assessment: str  # Full neutral assessment
    confidence_level: ConfidenceLevel
    red_flags: List[Dict[str, Any]] = field(default_factory=list)  # All red flags detected
    graphic_data: Optional[Dict[str, Any]] = None  # For visual generation
    key_findings: List[str] = field(default_factory=list)
    grounding_metadata: Optional[Dict[str, Any]] = None  # Web search grounding info

    def to_dict(self) -> Dict:
        """Convert to MongoDB-compatible dict"""
        data = asdict(self)
        data['confidence_level'] = self.confidence_level.value
        return data


@dataclass
class FCGDocument:
    """Main document structure for signify_fcg_pipeline collection"""
    session_id: str
    processing_status: ProcessingStatus

    # Input from X Bot
    mention_tweet_id: str
    original_tweet_id: Optional[str]  # Can be None if not a reply
    mention_author_username: str
    original_author_username: Optional[str]  # Can be None if not a reply
    raw_tweet: Dict[str, Any]
    related_tweets: List[Dict[str, Any]] = field(default_factory=list)

    # FCG Output
    stories: Optional[Stories] = None
    assessment: Optional[Assessment] = None

    # Timestamps (flat structure for XBot compatibility)
    created_at: datetime = field(default_factory=datetime.utcnow)
    updated_at: datetime = field(default_factory=datetime.utcnow)
    processed_at: Optional[datetime] = None
    published_at: Optional[datetime] = None

    # Publishing info
    published_tweet_id: Optional[str] = None
    tweet_id: Optional[str] = None  # Primary tweet ID being fact-checked

    # Error tracking (structured for XBot compatibility)
    error_message: Optional[str] = None
    error_details: Optional[Dict[str, Any]] = None
    error_tracking: Dict[str, Any] = field(default_factory=lambda: {
        'has_errors': False,
        'error_count': 0,
        'errors': []
    })

    # Locking mechanism for concurrent processing
    locked: bool = False
    locked_by: Optional[str] = None
    locked_at: Optional[datetime] = None

    # Retry mechanism for transient errors
    retry_count: int = 0
    max_retries: int = 3
    next_retry_at: Optional[datetime] = None
    retry_history: List[Dict[str, Any]] = field(default_factory=list)

    def to_dict(self) -> Dict:
        """Convert to MongoDB-compatible dict"""
        data = {
            'session_id': self.session_id,
            'processing_status': self.processing_status.value,
            'mention_tweet_id': self.mention_tweet_id,
            'original_tweet_id': self.original_tweet_id,
            'mention_author_username': self.mention_author_username,
            'original_author_username': self.original_author_username,
            'raw_tweet': self.raw_tweet,
            'related_tweets': self.related_tweets,
            'stories': self.stories.to_dict() if self.stories else None,
            'assessment': self.assessment.to_dict() if self.assessment else None,
            # Flat timestamp structure
            'created_at': self.created_at,
            'updated_at': self.updated_at,
            'processed_at': self.processed_at,
            'published_at': self.published_at,
            'published_tweet_id': self.published_tweet_id,
            'tweet_id': self.tweet_id,
            'error_message': self.error_message,
            'error_details': self.error_details,
            'error_tracking': self.error_tracking,
            'locked': self.locked,
            'locked_by': self.locked_by,
            'locked_at': self.locked_at,
            'retry_count': self.retry_count,
            'max_retries': self.max_retries,
            'next_retry_at': self.next_retry_at,
            'retry_history': self.retry_history
        }
        return data

    @classmethod
    def from_dict(cls, data: Dict) -> 'FCGDocument':
        """Create FCGDocument from MongoDB dict"""
        # Handle both nested timestamps (old) and flat timestamps (new)
        timestamps = data.get('timestamps', {})

        # Create Stories object if present
        stories = None
        if data.get('stories'):
            stories_data = data['stories']
            claims = [
                Claim(
                    claim_id=c['claim_id'],
                    claim_text=c['claim_text'],
                    claim_type=c['claim_type'],
                    verification_status=VerificationStatus(c['verification_status']),
                    confidence_score=c['confidence_score'],
                    credibility_score=c['credibility_score'],
                    sources=c.get('sources', []),
                    red_flags=c.get('red_flags', []),
                    context=c.get('context')
                )
                for c in stories_data['claims']
            ]
            stories = Stories(
                claims=claims,
                total_claims_extracted=stories_data['total_claims_extracted'],
                total_claims_verified=stories_data['total_claims_verified'],
                processing_metadata=stories_data.get('processing_metadata', {})
            )

        # Create Assessment object if present
        assessment = None
        if data.get('assessment'):
            a = data['assessment']
            assessment = Assessment(
                factuality_score=a['factuality_score'],
                credibility_score=a['credibility_score'],
                red_flag_count=a['red_flag_count'],
                primary_verdict=a['primary_verdict'],
                brief_summary=a['brief_summary'],
                detailed_assessment=a['detailed_assessment'],
                confidence_level=ConfidenceLevel(a['confidence_level']),
                red_flags=a.get('red_flags', []),
                graphic_data=a.get('graphic_data'),
                key_findings=a.get('key_findings', []),
                grounding_metadata=a.get('grounding_metadata')
            )

        # Default error tracking structure
        default_error_tracking = {
            'has_errors': False,
            'error_count': 0,
            'errors': []
        }

        return cls(
            session_id=data['session_id'],
            processing_status=ProcessingStatus(data['processing_status']),
            mention_tweet_id=data['mention_tweet_id'],
            original_tweet_id=data.get('original_tweet_id'),
            mention_author_username=data['mention_author_username'],
            original_author_username=data.get('original_author_username'),
            raw_tweet=data['raw_tweet'],
            related_tweets=data.get('related_tweets', []),
            stories=stories,
            assessment=assessment,
            # Support both flat and nested timestamp structures
            created_at=data.get('created_at') or timestamps.get('created_at', datetime.utcnow()),
            updated_at=data.get('updated_at', datetime.utcnow()),
            processed_at=data.get('processed_at') or timestamps.get('processed_at'),
            published_at=data.get('published_at') or timestamps.get('published_at'),
            published_tweet_id=data.get('published_tweet_id'),
            tweet_id=data.get('tweet_id'),
            error_message=data.get('error_message'),
            error_details=data.get('error_details'),
            error_tracking=data.get('error_tracking', default_error_tracking),
            locked=data.get('locked', False),
            locked_by=data.get('locked_by'),
            locked_at=data.get('locked_at'),
            retry_count=data.get('retry_count', 0),
            max_retries=data.get('max_retries', 3),
            next_retry_at=data.get('next_retry_at'),
            retry_history=data.get('retry_history', [])
        )


@dataclass
class GraphicData:
    """Data structure for generating assessment graphics"""
    factuality_score: int
    credibility_score: int
    verdict: str
    verdict_emoji: str  # ✅ ❌ ⚠️ ❓
    key_facts: List[str]  # Top 3 verified/false claims
    primary_sources: List[str]  # Top 3 source domains
    red_flags: List[str]  # Top red flags found
    confidence_level: str
    session_id: str

    def to_dict(self) -> Dict:
        """Convert to dict for JSON serialization"""
        return asdict(self)

    @classmethod
    def from_assessment(cls, assessment: Assessment, session_id: str) -> 'GraphicData':
        """Create GraphicData from Assessment"""
        verdict_emojis = {
            'Verified': '✅',
            'False': '❌',
            'Misleading': '⚠️',
            'Unverifiable': '❓',
            'Mixed': '🔀'
        }

        return cls(
            factuality_score=assessment.factuality_score,
            credibility_score=assessment.credibility_score,
            verdict=assessment.primary_verdict,
            verdict_emoji=verdict_emojis.get(assessment.primary_verdict, '❓'),
            key_facts=assessment.key_findings[:3],  # Top 3
            primary_sources=[],  # Will be populated from stories.claims
            red_flags=[],  # Will be populated from stories.claims
            confidence_level=assessment.confidence_level.value,
            session_id=session_id
        )


# Index definitions for MongoDB
INDEXES = [
    {'keys': [('session_id', 1)], 'unique': True},
    {'keys': [('processing_status', 1)]},
    {'keys': [('mention_tweet_id', 1)]},
    {'keys': [('original_tweet_id', 1)]},
    {'keys': [('tweet_id', 1)]},  # Primary tweet being fact-checked
    {'keys': [('created_at', -1)]},  # Flat timestamp structure
    {'keys': [('updated_at', -1)]},  # For finding recently updated docs
    {'keys': [('locked', 1), ('processing_status', 1)]},  # For claiming documents
    {'keys': [('published_tweet_id', 1)]},  # For tracking published responses
    {'keys': [('next_retry_at', 1), ('processing_status', 1)]},  # For retry scheduling
]


# Collection names
COLLECTION_NAME = 'signify_fcg_pipeline'
CACHE_COLLECTION = 'fcg_gemini_cache'
ERROR_LOG_COLLECTION = 'fcg_error_logs'