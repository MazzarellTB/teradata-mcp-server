#!/usr/bin/env python3
"""
Load CFPB complaints CSV into Teradata using direct SQL INSERT
This bypasses teradataml's column matching issues
"""

import pandas as pd
import teradatasql
import teradataml as tdml
import os
import sys
from huggingface_hub import hf_hub_download
import logging
import yaml
from pathlib import Path

logger = logging.getLogger("complaints_setup")


def get_default_complaints_config():
    """Default complaints configuration as fallback"""
    return {
        'databases': {
            'complaint_db': 'complaint_db',
            'model_db': 'complaint_db'
        },
        'tables': {
            'topics_table': 'complaints_topics',
            'topic_embeddings_table': 'topics_embeddings_store',
            'sql_log_embeddings': 'sql_log_embeddings',
            'semantic_results_table': 'semantic_search_results',
            'complaint_clusters_table': 'complaint_clusters',
            'complaint_results_table': 'complaint_clustering_results',
            'complaints_embeddings_table': 'cfpb_complaints_embeddings_store',
            'complaints_table': 'cfpb_complaints',
            'embedding_models_table': 'cfpb_embeddings_models',
            'embedding_tokenizers_table': 'cfpb_embeddings_tokenizers'
        },
        'model': {
            'model_id': 'bge-m3',
            'embedding_dimensions': 1024
        }
    }

def load_complaints_config():
    """Load complaints configuration from complaints_config.yml"""
    try:
        # Get the directory path
        current_dir = Path(__file__).parent
        # Point to config file in same folder
        config_path = current_dir / 'complaints_config.yml'
        with open(config_path, 'r') as file:
            logger.info(f"Loading complaints config from: {config_path}")
            return yaml.safe_load(file)
    except FileNotFoundError:
        logger.warning(f"Complaints config file not found: {config_path}, using defaults")
        return get_default_complaints_config()
    except Exception as e:
        logger.error(f"Error loading complaints config: {e}")
        return get_default_complaints_config()

config = load_complaints_config()

hostname = "vantage24.td.teradata.com"
username = "BYOM_LLM_USR"
password = "iuwB6vkMEXcDxldGevi("

# Configuration
csv_file = "cfpb_complaints.csv"
schema = config['databases']['complaint_db']
table_name = config['tables']['complaints_table']
embeddings_tokenizer_table = config['tables']['embedding_tokenizers_table']
embeddings_model_table = config['tables']['embedding_models_table']
full_table_name = f"{schema}.{table_name}"



def main():
    """Main execution"""
    print(f"\n{'='*80}")
    print("CFPB Complaints Direct SQL Load Utility")
    print(f"{'='*80}\n")
    
    # Check if file exists
    if not os.path.exists(csv_file):
        print(f"ERROR: CSV file not found: {csv_file}")
        sys.exit(1)
    
    file_size_mb = os.path.getsize(csv_file) / (1024 * 1024)
    print(f"CSV File: {csv_file}")
    print(f"File Size: {file_size_mb:.2f} MB\n")
    
    try:
        
        # Connect to Teradata
        print("Connecting to Teradata...")
        conn = teradatasql.connect(
            host=hostname,
            user=username,
            password=password
        )
        cur = conn.cursor()
        print("✓ Connected successfully!\n")
        
        # Drop and recreate table
        print(f"Dropping table {full_table_name} if exists...")
        try:
            cur.execute(f"DROP TABLE {full_table_name}")
            print(f"✓ Table dropped.\n")
        except Exception:
            print(f"  (Table did not exist)\n")
        
        # Create table
        print(f"Creating table {full_table_name}...")
        create_table_sql = f"""
        CREATE MULTISET TABLE {full_table_name}, FALLBACK,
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
        INSERT INTO {full_table_name} 
        (date_received, product, sub_product, issue, sub_issue, txt, 
         company_public_response, company, state, zip_code, tags, 
         consumer_consent_provided, submitted_via, date_sent_to_company, 
         company_response_to_consumer, timely_response, consumer_disputed, id)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """
        
        # Load CSV in chunks
        print(f"Loading CSV in chunks using direct SQL INSERT...")
        print("(This may take several minutes for large files...)\n")
        
        chunk_size = 50000  # 10K rows at a time for direct INSERT
        total_rows_loaded = 0
        chunk_num = 0
        
        for chunk_df in pd.read_csv(csv_file, chunksize=chunk_size):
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
        cur.execute(f"SELECT COUNT(*) FROM {full_table_name}")
        count = cur.fetchone()[0]
        print(f"\nVerification: Table contains {count:,} rows")


        model_name = config['model']['model_id']
        number_dimensions_output = config['model']['embedding_dimensions']
        model_file_name = "model_int8.onnx"

        # Step 1: Download Model from Teradata HuggingFace Page

        hf_hub_download(repo_id=f"Teradata/{model_name}", filename=f"onnx/{model_file_name}", local_dir="./")
        hf_hub_download(repo_id=f"Teradata/{model_name}", filename=f"tokenizer.json", local_dir="./")

        tdml.create_context(host = hostname, 
                    username= username, 
                    password = password)


                # Drop and recreate table
        print(f"Dropping table {embeddings_tokenizer_table} if exists...")
        try:
            cur.execute(f"DROP TABLE {embeddings_tokenizer_table}")
            print(f"✓ Table dropped.\n")
        except Exception:
            print(f"  (Table did not exist)\n")
        
        print(f"Dropping table {embeddings_model_table} if exists...")
        try:
            cur.execute(f"DROP TABLE {embeddings_model_table}")
            print(f"✓ Table dropped.\n")
        except Exception:
            print(f"  (Table did not exist)\n")

        # Step 3: Load Models into Vantage
        # a) Embedding model
        tdml.save_byom(model_id = model_name, # must be unique in the models table
                    model_file = f"onnx/{model_file_name}",
                    table_name = embeddings_model_table )
        # b) Tokenizer
        tdml.save_byom(model_id = model_name, # must be unique in the models table
                    model_file = 'tokenizer.json',
                    table_name = embeddings_tokenizer_table) 


        input_chunk_table = "cfpb_complaints_chunks"
        output_table = config['tables']['complaints_embeddings_table']


        try:
            tdml.db_drop_table(output_table)
        except:
            True

        try:
            tdml.db_drop_table(input_chunk_table)
        except:
            True
        tdml.execute_sql(f"""
            create table {input_chunk_table}
            as
            (
            select id, txt from
                    byom_extended_universe.ChunkText(
                        on (select * from {table_name})
                        on (select model as tokenizer from {embeddings_tokenizer_table} where model_id = '{model_name}') DIMENSION
                        using
                            MaxTokens(8194)
                            FirstNChunks(1)
                    ) a
            ) with data
            """
        )
        print(f"✓ Input chunk table created successfully.\n")

        tdml.execute_sql(f"""
            create table {output_table}
            as (
            SELECT 
                    *
            from mldb.ONNXEmbeddings(
                    on (select id, txt from {input_chunk_table}) as InputTable
                    on (select * from {embeddings_model_table} where model_id = '{model_name}')  DIMENSION
                    on (select model as tokenizer from {embeddings_tokenizer_table} where model_id = '{model_name}')  DIMENSION
                    using
                        Accumulate('id', 'txt') 
                        ModelOutputTensor('sentence_embedding')
                        OutputFormat('FLOAT32({number_dimensions_output})')
                        --overwritechachedmodel('true')
                ) a
            ) with data
            """
        )
        print(f"✓ Output table created successfully.\n")
        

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

