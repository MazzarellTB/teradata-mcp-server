#!/usr/bin/env python3
"""
Load CFPB complaints CSV into Teradata using direct SQL INSERT
This bypasses teradataml's column matching issues
"""

import pandas as pd
import teradatasql
import os
import sys

# Configuration
CSV_FILE = "/Users/matt.mazzarell/Downloads/complaints_cfpb_full.csv"
SCHEMA = "BYOM_LLM_USR"
TABLE_NAME = "cfpb_complaints"
FULL_TABLE_NAME = f"{SCHEMA}.{TABLE_NAME}"

def main():
    """Main execution"""
    print(f"\n{'='*80}")
    print("CFPB Complaints Direct SQL Load Utility")
    print(f"{'='*80}\n")
    
    # Check if file exists
    if not os.path.exists(CSV_FILE):
        print(f"ERROR: CSV file not found: {CSV_FILE}")
        sys.exit(1)
    
    file_size_mb = os.path.getsize(CSV_FILE) / (1024 * 1024)
    print(f"CSV File: {CSV_FILE}")
    print(f"File Size: {file_size_mb:.2f} MB\n")
    
    try:
        # Preview top 10 records
        print("="*80)
        print("PREVIEW: Top 10 records")
        print("="*80 + "\n")
        
        preview_df = pd.read_csv(CSV_FILE, nrows=10)
        print(f"Total columns: {len(preview_df.columns)}")
        print(f"Columns: {list(preview_df.columns)}\n")
        print(preview_df.head())
        print(f"\n{'='*80}\n")
        
        # Connect to Teradata
        print("Connecting to Teradata...")
        conn = teradatasql.connect(
            host='vantage24.td.teradata.com',
            user='BYOM_LLM_USR',
            password='iuwB6vkMEXcDxldGevi('
        )
        cur = conn.cursor()
        print("✓ Connected successfully!\n")
        
        # Drop and recreate table
        print(f"Dropping table {FULL_TABLE_NAME} if exists...")
        try:
            cur.execute(f"DROP TABLE {FULL_TABLE_NAME}")
            print(f"✓ Table dropped.\n")
        except Exception:
            print(f"  (Table did not exist)\n")
        
        # Create table
        print(f"Creating table {FULL_TABLE_NAME}...")
        create_table_sql = f"""
        CREATE MULTISET TABLE {FULL_TABLE_NAME}, FALLBACK,
            NO BEFORE JOURNAL,
            NO AFTER JOURNAL,
            CHECKSUM = DEFAULT,
            DEFAULT MERGEBLOCKRATIO,
            MAP = TD_MAP1
            (
                date_received DATE FORMAT 'YYYY/MM/DD',
                product VARCHAR(2000) CHARACTER SET UNICODE NOT CASESPECIFIC,
                sub_product VARCHAR(2000) CHARACTER SET UNICODE NOT CASESPECIFIC,
                issue VARCHAR(2000) CHARACTER SET UNICODE NOT CASESPECIFIC,
                sub_issue VARCHAR(2000) CHARACTER SET UNICODE NOT CASESPECIFIC,
                txt VARCHAR(32000) CHARACTER SET UNICODE NOT CASESPECIFIC,
                company_public_response VARCHAR(2000) CHARACTER SET UNICODE NOT CASESPECIFIC,
                company VARCHAR(2000) CHARACTER SET UNICODE NOT CASESPECIFIC,
                state VARCHAR(2000) CHARACTER SET UNICODE NOT CASESPECIFIC,
                zip_code VARCHAR(2000) CHARACTER SET UNICODE NOT CASESPECIFIC,
                tags VARCHAR(2000) CHARACTER SET UNICODE NOT CASESPECIFIC,
                consumer_consent_provided VARCHAR(2000) CHARACTER SET UNICODE NOT CASESPECIFIC,
                submitted_via VARCHAR(2000) CHARACTER SET UNICODE NOT CASESPECIFIC,
                date_sent_to_company VARCHAR(2000) CHARACTER SET UNICODE NOT CASESPECIFIC,
                company_response_to_consumer VARCHAR(2000) CHARACTER SET UNICODE NOT CASESPECIFIC,
                timely_response VARCHAR(2000) CHARACTER SET UNICODE NOT CASESPECIFIC,
                consumer_disputed VARCHAR(2000) CHARACTER SET UNICODE NOT CASESPECIFIC,
                id BIGINT
            )
        PRIMARY INDEX (id);
        """
        cur.execute(create_table_sql)
        print(f"✓ Table created successfully.\n")
        
        # Define column mapping
        column_mapping = {
            'Date received': 'date_received',
            'Product': 'product',
            'Sub-product': 'sub_product',
            'Issue': 'issue',
            'Sub-issue': 'sub_issue',
            'Consumer complaint narrative': 'txt',
            'Company public response': 'company_public_response',
            'Company': 'company',
            'State': 'state',
            'ZIP code': 'zip_code',
            'Tags': 'tags',
            'Consumer consent provided?': 'consumer_consent_provided',
            'Submitted via': 'submitted_via',
            'Date sent to company': 'date_sent_to_company',
            'Company response to consumer': 'company_response_to_consumer',
            'Timely response?': 'timely_response',
            'Consumer disputed?': 'consumer_disputed',
            'Complaint ID': 'id'
        }
        
        # Prepare INSERT statement
        insert_sql = f"""
        INSERT INTO {FULL_TABLE_NAME} 
        (date_received, product, sub_product, issue, sub_issue, txt, 
         company_public_response, company, state, zip_code, tags, 
         consumer_consent_provided, submitted_via, date_sent_to_company, 
         company_response_to_consumer, timely_response, consumer_disputed, id)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """
        
        # Load CSV in chunks
        print(f"Loading CSV in chunks using direct SQL INSERT...")
        print("(This may take several minutes for large files...)\n")
        
        chunk_size = 10000  # 10K rows at a time for direct INSERT
        total_rows_loaded = 0
        chunk_num = 0
        
        for chunk_df in pd.read_csv(CSV_FILE, chunksize=chunk_size):
            chunk_num += 1
            
            # Rename columns
            chunk_df.rename(columns=column_mapping, inplace=True)
            
            # Ensure column order
            column_order = ['date_received', 'product', 'sub_product', 'issue', 'sub_issue', 
                          'txt', 'company_public_response', 'company', 'state', 'zip_code', 
                          'tags', 'consumer_consent_provided', 'submitted_via', 
                          'date_sent_to_company', 'company_response_to_consumer', 
                          'timely_response', 'consumer_disputed', 'id']
            chunk_df = chunk_df[column_order]
            
            # Replace NaN with None for SQL NULL
            chunk_df = chunk_df.where(pd.notnull(chunk_df), None)
            
            print(f"  Inserting chunk {chunk_num} ({len(chunk_df):,} rows)...")
            
            # Execute batch insert
            data_tuples = [tuple(row) for row in chunk_df.values]
            cur.executemany(insert_sql, data_tuples)
            
            total_rows_loaded += len(chunk_df)
            print(f"  ✓ Chunk {chunk_num} inserted. Total rows: {total_rows_loaded:,}")
        
        # Commit transaction
        conn.commit()
        print(f"\n✓ All data committed! Total: {total_rows_loaded:,} rows")
        
        # Verify
        cur.execute(f"SELECT COUNT(*) FROM {FULL_TABLE_NAME}")
        count = cur.fetchone()[0]
        print(f"\nVerification: Table contains {count:,} rows")
        
        # Show sample
        cur.execute(f"SELECT * FROM {FULL_TABLE_NAME} SAMPLE 5")
        print("\nSample of loaded data:")
        for row in cur.fetchall():
            print(row)
        
    except Exception as e:
        print(f"\n{'='*80}")
        print(f"ERROR: {str(e)}")
        print(f"{'='*80}\n")
        import traceback
        traceback.print_exc()
        sys.exit(1)
    
    finally:
        try:
            cur.close()
            conn.close()
            print("\n✓ Teradata connection closed.")
        except:
            pass

if __name__ == "__main__":
    main()

