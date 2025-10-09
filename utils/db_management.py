#!/usr/bin/env python3
"""
FCG Database Management Utility
Advanced database operations for Signify FCG
"""

import os
import sys
from pathlib import Path
from typing import Optional, Dict, List
from datetime import datetime, timedelta
from pymongo import MongoClient
from dotenv import load_dotenv

# Add parent directory to path
sys.path.append(str(Path(__file__).parent.parent))
from models.fcg_schemas import COLLECTION_NAME, CACHE_COLLECTION, ERROR_LOG_COLLECTION, INDEXES

# Load environment variables
env_path = Path(__file__).parent.parent / 'config' / '.env'
load_dotenv(env_path)

# Colors for terminal output
GREEN = '\033[92m'
RED = '\033[91m'
YELLOW = '\033[93m'
BLUE = '\033[94m'
ENDC = '\033[0m'


class FCGDatabaseManager:
    """Database management utility for FCG"""

    def __init__(self):
        """Initialize database connection"""
        self.mongodb_uri = os.getenv('MONGODB_URI')
        self.database_name = os.getenv('MONGODB_DATABASE', 'signify_fcg')

        if not self.mongodb_uri:
            raise ValueError("MONGODB_URI not set in environment")

        self.client = MongoClient(self.mongodb_uri, serverSelectionTimeoutMS=5000)
        self.db = self.client[self.database_name]
        self.collection = self.db[COLLECTION_NAME]
        self.cache_collection = self.db[CACHE_COLLECTION]
        self.error_collection = self.db[ERROR_LOG_COLLECTION]

    def get_statistics(self) -> Dict:
        """Get comprehensive database statistics"""
        stats = {
            'database': self.database_name,
            'collections': {},
            'pipeline_status_breakdown': {},
            'total_documents': 0
        }

        # Pipeline collection stats
        pipeline_count = self.collection.count_documents({})
        stats['collections']['pipeline'] = {
            'count': pipeline_count,
            'collection_name': COLLECTION_NAME
        }
        stats['total_documents'] += pipeline_count

        # Status breakdown
        for status in ['new', 'processing', 'completed', 'error', 'published']:
            count = self.collection.count_documents({'processing_status': status})
            stats['pipeline_status_breakdown'][status] = count

        # Locked documents
        locked_count = self.collection.count_documents({'locked': True})
        stats['pipeline_status_breakdown']['locked'] = locked_count

        # Cache stats
        cache_count = self.cache_collection.count_documents({})
        stats['collections']['cache'] = {
            'count': cache_count,
            'collection_name': CACHE_COLLECTION
        }

        # Error logs stats
        error_count = self.error_collection.count_documents({})
        stats['collections']['errors'] = {
            'count': error_count,
            'collection_name': ERROR_LOG_COLLECTION
        }

        # Recent activity (last 24 hours)
        yesterday = datetime.utcnow() - timedelta(days=1)
        recent_count = self.collection.count_documents({
            'created_at': {'$gte': yesterday}
        })
        stats['recent_activity_24h'] = recent_count

        return stats

    def print_statistics(self):
        """Print formatted statistics"""
        stats = self.get_statistics()

        print(f"\n{BLUE}{'='*60}{ENDC}")
        print(f"{BLUE}   FCG Database Statistics{ENDC}")
        print(f"{BLUE}{'='*60}{ENDC}\n")

        print(f"Database: {GREEN}{stats['database']}{ENDC}")
        print(f"Total Documents: {GREEN}{stats['total_documents']}{ENDC}")
        print(f"Recent Activity (24h): {GREEN}{stats['recent_activity_24h']}{ENDC}\n")

        # Collections
        print(f"{YELLOW}Collections:{ENDC}")
        for name, data in stats['collections'].items():
            print(f"  • {name.capitalize()}: {data['count']} documents")

        # Pipeline status breakdown
        print(f"\n{YELLOW}Pipeline Status Breakdown:{ENDC}")
        for status, count in stats['pipeline_status_breakdown'].items():
            color = GREEN if count == 0 and status in ['locked', 'error'] else BLUE
            if status == 'error' and count > 0:
                color = RED
            print(f"  • {status.capitalize()}: {color}{count}{ENDC}")

        print(f"\n{BLUE}{'='*60}{ENDC}\n")

    def clear_collection(self, collection_name: str, filter_query: Optional[Dict] = None) -> int:
        """
        Clear documents from a collection

        Args:
            collection_name: Name of collection to clear
            filter_query: Optional filter for selective deletion

        Returns:
            Number of documents deleted
        """
        collection = self.db[collection_name]
        query = filter_query or {}
        result = collection.delete_many(query)
        return result.deleted_count

    def clear_by_status(self, status: str) -> int:
        """Clear documents with specific status"""
        return self.clear_collection(COLLECTION_NAME, {'processing_status': status})

    def clear_stuck_documents(self, timeout_minutes: int = 5) -> int:
        """Clear documents locked longer than timeout"""
        timeout_threshold = datetime.utcnow() - timedelta(minutes=timeout_minutes)
        return self.clear_collection(
            COLLECTION_NAME,
            {
                'locked': True,
                'locked_at': {'$lt': timeout_threshold}
            }
        )

    def clear_old_documents(self, days: int = 30) -> int:
        """Clear documents older than specified days"""
        cutoff_date = datetime.utcnow() - timedelta(days=days)
        return self.clear_collection(
            COLLECTION_NAME,
            {
                'created_at': {'$lt': cutoff_date},
                'processing_status': 'published'
            }
        )

    def verify_indexes(self) -> List[str]:
        """Verify and recreate indexes if needed"""
        current_indexes = list(self.collection.list_indexes())
        current_index_names = [idx['name'] for idx in current_indexes]

        created_indexes = []
        for index_spec in INDEXES:
            try:
                index_name = self.collection.create_index(**index_spec)
                if index_name not in current_index_names:
                    created_indexes.append(index_name)
            except Exception as e:
                print(f"{RED}Error creating index: {e}{ENDC}")

        return created_indexes

    def reset_locked_documents(self) -> int:
        """Reset all locked documents to new status"""
        result = self.collection.update_many(
            {'locked': True},
            {
                '$set': {
                    'locked': False,
                    'locked_by': None,
                    'locked_at': None,
                    'processing_status': 'new'
                }
            }
        )
        return result.modified_count

    def reprocess_errors(self) -> int:
        """Reset error documents to new status for reprocessing"""
        result = self.collection.update_many(
            {'processing_status': 'error'},
            {
                '$set': {
                    'processing_status': 'new',
                    'locked': False,
                    'locked_by': None,
                    'locked_at': None
                }
            }
        )
        return result.modified_count

    def export_errors(self, output_file: str = 'fcg_errors.json'):
        """Export error documents to JSON file"""
        import json

        errors = list(self.collection.find(
            {'processing_status': 'error'},
            {'_id': 0}
        ))

        output_path = Path(__file__).parent.parent / output_file
        with open(output_path, 'w') as f:
            json.dump(errors, f, indent=2, default=str)

        print(f"{GREEN}Exported {len(errors)} error documents to {output_path}{ENDC}")

    def close(self):
        """Close database connection"""
        self.client.close()


def main():
    """Main CLI interface"""
    import argparse

    parser = argparse.ArgumentParser(description='FCG Database Management Utility')
    parser.add_argument('command', choices=[
        'stats', 'clear-all', 'clear-status', 'clear-stuck', 'clear-old',
        'verify-indexes', 'reset-locked', 'reprocess-errors', 'export-errors'
    ], help='Command to execute')
    parser.add_argument('--status', help='Status to clear (for clear-status)')
    parser.add_argument('--days', type=int, default=30, help='Days threshold (for clear-old)')
    parser.add_argument('--timeout', type=int, default=5, help='Timeout in minutes (for clear-stuck)')

    args = parser.parse_args()

    try:
        manager = FCGDatabaseManager()

        if args.command == 'stats':
            manager.print_statistics()

        elif args.command == 'clear-all':
            print(f"{YELLOW}Clearing all collections...{ENDC}")
            pipeline_count = manager.clear_collection(COLLECTION_NAME)
            cache_count = manager.clear_collection(CACHE_COLLECTION)
            error_count = manager.clear_collection(ERROR_LOG_COLLECTION)
            print(f"{GREEN}✅ Cleared {pipeline_count} pipeline documents{ENDC}")
            print(f"{GREEN}✅ Cleared {cache_count} cache entries{ENDC}")
            print(f"{GREEN}✅ Cleared {error_count} error logs{ENDC}")

        elif args.command == 'clear-status':
            if not args.status:
                print(f"{RED}Error: --status required for clear-status{ENDC}")
                return 1
            count = manager.clear_by_status(args.status)
            print(f"{GREEN}✅ Cleared {count} documents with status '{args.status}'{ENDC}")

        elif args.command == 'clear-stuck':
            count = manager.clear_stuck_documents(args.timeout)
            print(f"{GREEN}✅ Cleared {count} stuck documents (timeout: {args.timeout} min){ENDC}")

        elif args.command == 'clear-old':
            count = manager.clear_old_documents(args.days)
            print(f"{GREEN}✅ Cleared {count} old documents (older than {args.days} days){ENDC}")

        elif args.command == 'verify-indexes':
            indexes = manager.verify_indexes()
            if indexes:
                print(f"{GREEN}✅ Created {len(indexes)} new indexes{ENDC}")
            else:
                print(f"{GREEN}✅ All indexes already exist{ENDC}")

        elif args.command == 'reset-locked':
            count = manager.reset_locked_documents()
            print(f"{GREEN}✅ Reset {count} locked documents to 'new' status{ENDC}")

        elif args.command == 'reprocess-errors':
            count = manager.reprocess_errors()
            print(f"{GREEN}✅ Reset {count} error documents for reprocessing{ENDC}")

        elif args.command == 'export-errors':
            manager.export_errors()

        manager.close()
        return 0

    except Exception as e:
        print(f"{RED}Error: {e}{ENDC}")
        import traceback
        traceback.print_exc()
        return 1


if __name__ == '__main__':
    sys.exit(main())
