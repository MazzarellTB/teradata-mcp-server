"""Complaints-focused analytic tools."""

from __future__ import annotations

import logging
import uuid
import yaml
from datetime import datetime
from pathlib import Path
from typing import Any

from teradatasql import TeradataConnection

from teradata_mcp_server.tools.utils import create_response, rows_to_json

logger = logging.getLogger("teradata_mcp_server")


def _normalize_iso_date(date_value: str | None) -> str | None:
    """Validate and normalize user-provided ISO date strings."""
    if not date_value:
        return None
    try:
        normalized = datetime.strptime(date_value, "%Y-%m-%d").date().isoformat()
    except ValueError as exc:  # pragma: no cover - defensive guard
        raise ValueError(
            f"Invalid date '{date_value}'. Expected format YYYY-MM-DD."
        ) from exc
    return normalized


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


def handle_sql_search_clusterComplaints(
    conn: TeradataConnection,
    search_prompt: str = "overdraft fees",
    start_date: str | None = None,
    end_date: str | None = None,
    *args: Any,
    **kwargs: Any,
):
    """
        **Execute a vector search on the Consumer Financial Protection Bureau (CFPB) dataset in Teradata Vantage**

        Parameters:
            start_date: Optional ISO date (YYYY-MM-DD) to include complaints on/after this date.
            end_date: Optional ISO date (YYYY-MM-DD) to include complaints on/before this date.

        This tool searches the complaints dataset in vantage based on a prompt given by the end user then performs a clustering analysis of text data to identify sub topics

        CFPB DATABASE FIELD METADATA:
        Temporal Fields:

        date_received: Date the CFPB received the complaint from the consumer (Format: MM/DD/YYYY)
        date_sent_to_company: Date the CFPB forwarded the complaint to the company for response (Format: MM/DD/YYYY)

        Product Classification:

        product: Primary product category identified in the complaint (e.g., Credit card, Mortgage, Student loan, Bank account or service)
        sub_product: Specific product subcategory providing granular classification (e.g., General-purpose credit card, Conventional home mortgage, Federal student loan, Checking account)

        Issue Classification:

        issue: Primary issue or problem the consumer identified in their complaint (e.g., Incorrect information on credit report, Problem with a purchase or transfer, Trouble during payment process)
        sub_issue: Detailed subcategory providing specific context for the primary issue

        Narrative Content:

        consumer_complaint_narrative: Consumer's detailed description of the complaint incident (text field, only included if consumer opted to share publicly)
        company_public_response: Company's optional public-facing response addressing the complaint (text field)

        Entity Information:

        company: Name of the financial institution or company against which the complaint was filed

        Geographic Information:

        state: Two-letter U.S. state abbreviation indicating consumer's location
        zip_code: Five-digit postal ZIP code for consumer's location

        Consumer Attributes:

        tags: Special demographic or status identifiers (e.g., "Servicemember", "Older American", "Vulnerable Consumer")
        consumer_consent_provided: Indicates whether consumer authorized public disclosure of complaint narrative (Values: "Consent provided", "Consent not provided", "N/A")

        Submission Metadata:

        submitted_via: Channel through which the complaint was submitted to CFPB (Values: Web, Referral, Phone, Postal mail, Fax, Email)

        Response Tracking:

        company_response_to_consumer: Company's resolution action taken (Values: "Closed with explanation", "Closed with monetary relief", "Closed with non-monetary relief", "Closed without relief", "In progress")
        timely_response: Boolean indicator of whether company responded within required timeframe (Values: "Yes", "No")
        consumer_disputed: Indicates if consumer disagreed with company's response (Values: "Yes", "No", null)

        Unique Identifier:

        complaint_id: System-generated unique identification number for tracking and referencing each complaint

        k:

        total number of clusters

        td_clusterid_kmeans:

        cluster identifier for each complaint



        
        **DETAILED CLUSTER ANALYSIS CAPABILITIES:**
        - **CLUSTER ANALYSIS**: Analyze the consumer complaint narrative to derive a topic for each cluster
        - **Time Dependencies**: Find out if any well known events could have been captured in a cluster
        - **Suggest remediation options**: Identify any options to remediate the complaint
        - **Consider Sentiment or Customer emotions**: Describe how the customer is feeling relative to the complaint
        - **Root cause identification**: Consider the root cause of the complaint not just the outcome
        

        **OUTPUT INCLUDES:**
        - list exact amount of complaints in each cluster
        - list exact overall count of complaints in the returned dataset
        - List number of clusters
        - Summaries of each cluster with notable findings
        - Don't make reference to the silhouette scores
        - Leverages metadata of the complaint
        - Can propose language for the complaint remediator to consider when resolving the complaint with the cusotmer

        **Drill down capabilities:** - upon user request, provide the following:
        -provide time series visualization of the complaints over time
        -provide a table of counts for each company invovled
        -short executive summary of key findings

        **complaint examples**
        -use the queries in context to show examples of complaints and offer remediation email text to the user

        
        """

    complaints_config = load_complaints_config()

    schema = complaints_config['databases']['complaint_db']
    similarity_threshold = 0.35
    max_clusters = 14

    topics_table = complaints_config['tables']['topics_table']
    topic_embeddings_table = complaints_config['tables']['topic_embeddings_table']
    semantic_results_table = complaints_config['tables']['semantic_results_table']
    complaint_clusters_table = complaints_config['tables']['complaint_clusters_table']
    complaint_results_table =  complaints_config['tables']['complaint_results_table']

    model_name = complaints_config['model']['model_id']
    dimensions = complaints_config['model']['embedding_dimensions']

    complaints_embeddings_table = complaints_config['tables']['complaints_embeddings_table']
    complaints_table = complaints_config['tables']['complaints_table']
    embedding_models_table = complaints_config['tables']['embedding_models_table']
    embedding_tokenizers_table = complaints_config['tables']['embedding_tokenizers_table']

    normalized_start = _normalize_iso_date(start_date)
    normalized_end = _normalize_iso_date(end_date)
    date_filters: list[str] = []
    if normalized_start:
        date_filters.append(f"e_tgt.date_received >= DATE '{normalized_start}'")
    if normalized_end:
        date_filters.append(f"e_tgt.date_received <= DATE '{normalized_end}'")
    date_filter_clause = ""
    if date_filters:
        date_filter_clause = " AND " + " AND ".join(date_filters)

    with conn.cursor() as cur:
        cur.execute(f"DATABASE {schema}")

        cur.execute(
            f"""
            CREATE VOLATILE TABLE {topics_table} (
                id INT,
                txt VARCHAR(2048)
            ) PRIMARY INDEX (id) ON COMMIT PRESERVE ROWS;
            """
        )
        cur.execute(
            f"INSERT INTO {topics_table} (id, txt) VALUES (?, ?)",
            (1, search_prompt),
        )

        cur.execute(
            f"""
            CREATE VOLATILE TABLE {topic_embeddings_table} AS (
                SELECT
                    *
                FROM mldb.ONNXEmbeddings(
                    ON (SELECT id, txt FROM {topics_table}) AS InputTable
                    ON (SELECT * FROM {embedding_models_table} WHERE model_id = '{model_name}') DIMENSION
                    ON (SELECT model AS tokenizer FROM {embedding_tokenizers_table} WHERE model_id = '{model_name}') DIMENSION
                    USING
                        Accumulate('id', 'txt')
                        ModelOutputTensor('sentence_embedding')
                        OutputFormat('FLOAT32({dimensions})')
                ) a
            ) WITH DATA PRIMARY INDEX (id) ON COMMIT PRESERVE ROWS;
            """
        )

        cur.execute(
            f"""
            CREATE MULTISET VOLATILE TABLE {semantic_results_table} AS (
                SELECT
                    dt.target_id AS id,
                    dt.reference_id,
                    e_tgt.txt AS target_txt,
                    e_ref.txt AS reference_txt,
                    (1.0 - dt.distance) AS similarity
                FROM TD_VECTORDISTANCE (
                    ON (
                        SELECT emb.*
                        FROM {complaints_embeddings_table} emb
                        INNER JOIN {complaints_table} e_tgt ON CAST(e_tgt.id AS INT) = emb.id
                        WHERE 1=1{date_filter_clause}
                    ) AS TargetTable
                    ON {topic_embeddings_table} AS ReferenceTable DIMENSION
                    USING
                        TargetIDColumn('id')
                        TargetFeatureColumns('[emb_0:emb_1023]')
                        RefIDColumn('id')
                        RefFeatureColumns('[emb_0:emb_1023]')
                        DistanceMeasure('cosine')
                        TopK(-1)
                ) AS dt
                JOIN {complaints_table} e_tgt ON CAST(e_tgt.id AS INT) = dt.target_id
                JOIN {topic_embeddings_table} e_ref ON e_ref.id = dt.reference_id
                WHERE (1.0 - dt.distance) >= {similarity_threshold}
            ) WITH DATA ON COMMIT PRESERVE ROWS;
            """
        )

        cur.execute(f"SELECT COUNT(*) FROM {semantic_results_table}")
        complaint_count = cur.fetchone()[0]
        logger.info(
            "Semantic search found %s complaints matching '%s' with similarity >= %.2f",
            complaint_count,
            search_prompt,
            similarity_threshold,
        )

        if complaint_count == 0:
            metadata = {
                "tool_name": "sql_initial_prompt_then_clusterComplaints",
                "retrieval_parameters": {
                    "search_prompt": search_prompt,
                    "similarity_threshold": similarity_threshold,
                    "schema": schema,
                    "start_date": normalized_start,
                    "end_date": normalized_end,
                },
                "complaints_matched": complaint_count,
                "cluster_summary": [],
            }
            return create_response([], metadata)

        clusters_requested = min(max_clusters, complaint_count)
        min_improvement_threshold = 0.010  # Stop if improvement is less than 0.01
        prev_silhouette_score = None
        optimal_k = 2  # Track the best k value
        
        for k in range(2, clusters_requested + 1):  # Execute once with k=12 clusters
        #        for k in range(12, max_clusters, 3):
            
            try:
                cur.execute(f"DROP TABLE {complaint_clusters_table}")
            except Exception as e:
                True

            cur.execute(
                f"""
                CREATE VOLATILE TABLE {complaint_clusters_table} AS (
                    SELECT
                        td_clusterid_kmeans,
                        {k} AS k,
                        a.*
                    FROM TD_KMeans (
                        ON (
                            SELECT
                                a.*
                            FROM {complaints_embeddings_table} a
                            JOIN {semantic_results_table} b ON a.id = b.id
                        ) AS InputTable
                        USING
                            IdColumn('id')
                            TargetColumns('[2:385]')
                            NumClusters({k})
                            Seed(10)
                            StopThreshold(0.0395)
                            OutputClusterAssignment('true')
                            MaxIterNum(100)
                    ) AS dt
                    JOIN {complaints_table} a ON a.id = dt.id
                ) WITH DATA PRIMARY INDEX (id) ON COMMIT PRESERVE ROWS;
                """
            )

            try:
                cur.execute(f"DROP TABLE {complaint_results_table}")
            except Exception as e:
                True

            cur.execute(
                f"""
                CREATE TABLE {complaint_results_table} AS (
                    SELECT
                        z.*,
                        s1.silhouette_score AS overall_silhouette_score
                    FROM {complaint_clusters_table} z
                    CROSS JOIN (
                        SELECT
                            *
                        FROM TD_Silhouette(
                            ON (
                                SELECT
                                    td_clusterid_kmeans,
                                    b.*
                                FROM {complaint_clusters_table} a
                                JOIN {complaints_embeddings_table} b ON a.id = b.id
                            ) AS InputTable
                            USING
                                IdColumn('id')
                                ClusterIdColumn('td_clusterid_kmeans')
                                TargetColumns('[4:]')
                                OutputType('SCORE')
                        ) AS dt
                    ) AS s1
                ) WITH DATA PRIMARY INDEX (id);
                """
            )
            
            # Get current silhouette score to check for diminishing returns
            cur.execute(
                f"""
                SELECT MAX(overall_silhouette_score) AS current_silhouette
                FROM {complaint_results_table}
                """
            )
            current_silhouette = cur.fetchone()[0]
            
            # Check for diminishing returns
            if prev_silhouette_score is not None:
                improvement = current_silhouette - prev_silhouette_score
                
                logger.info(
                    "k=%d: silhouette=%.4f, improvement=%+.4f",
                    k, current_silhouette, improvement
                )
                
                # Stop if improvement is below threshold (diminishing returns)
                if improvement < min_improvement_threshold:
                    logger.info(
                        "Stopping iteration: improvement (%.4f) below threshold (%.4f). "
                        "Using k=%d as optimal cluster count.",
                        improvement, min_improvement_threshold, k
                    )
                    optimal_k = k
                    break
                
                # Also stop if score is declining
                if improvement < 0:
                    logger.info(
                        "Stopping iteration: silhouette score declining (%.4f). "
                        "Using k=%d as optimal cluster count.",
                        improvement, k - 1
                    )
                    optimal_k = k - 1
                    # Need to revert to previous k by recreating the tables
                    break
            else:
                logger.info("k=%d: silhouette=%.4f (baseline)", k, current_silhouette)
            
            prev_silhouette_score = current_silhouette
            optimal_k = k  # Update optimal_k as we go
        


        cur.execute(
            f"""SELECT *
                        FROM {complaint_results_table}
                        QUALIFY
                        ROW_NUMBER() OVER (
                        PARTITION BY td_clusterid_kmeans
                        ORDER BY id DESC
                    ) <= 10;"""
        )
        data = rows_to_json(cur.description, cur.fetchall())

        cur.execute(
            f"""
            SELECT
                td_clusterid_kmeans,
                COUNT(*) AS complaints_in_cluster
            FROM {complaint_results_table}
            GROUP BY td_clusterid_kmeans
            ORDER BY td_clusterid_kmeans
            """
        )
        cluster_summary = rows_to_json(cur.description, cur.fetchall())

        for temp_table in [
            topics_table,
            topic_embeddings_table,
            semantic_results_table,
            complaint_clusters_table,
            #complaint_results_table,
        ]:
            try:
                cur.execute(f"DROP TABLE {temp_table}")
            except Exception:
                logger.debug("Drop table failed or already removed: %s", temp_table)

    metadata = {
        "tool_name": "sql_initial_prompt_then_clusterComplaints",
        "retrieval_parameters": {
            "search_prompt": search_prompt,
            "similarity_threshold": similarity_threshold,
            "clusters_requested": clusters_requested,
            "optimal_k": optimal_k,
            "min_improvement_threshold": min_improvement_threshold,
            "final_silhouette_score": float(prev_silhouette_score) if prev_silhouette_score else None,
            "schema": schema,
            "start_date": normalized_start,
            "end_date": normalized_end,
        },
        "complaints_matched": complaint_count,
        "cluster_summary": cluster_summary,
    }

    return create_response(data, metadata)


def handle_sql_search_retrieveComplaints(
    conn: TeradataConnection,
    results_table_name: str = "complaint_clustering_results",
    cluster_id: int = 1,
    limit: int | None = None,
):
    """
    **Retrieve all complaints from a specific cluster number**
    
    Parameters:
        results_table_name: The name of the clustering results table (e.g., 'complaint_clustering_results_a1b2c3d4')
        cluster_id: The cluster ID/number to retrieve complaints from (required)
        limit: Optional maximum number of complaints to return (default: no limit, returns all)
    
    This tool retrieves all complaints belonging to a specific cluster from an existing clustering results table.
    Use this tool after running the clustering analysis (handle_sql_search_clusterComplaints) to drill down 
    into specific clusters of interest.
    
    **Use Cases:**
    - Examine all complaints in a cluster to understand the common theme
    - Extract specific cluster data for further analysis or reporting
    - Generate detailed reports for specific complaint categories
    - Create remediation strategies for a specific cluster
    
    **Output Includes:**
    - Complete complaint narratives for all complaints in the cluster
    - All metadata fields (company, product, date_received, etc.)
    - Cluster assignment and silhouette scores
    
    **Note:** The results_table_name should be the table created by the clustering tool. 
    This table is not dropped automatically so it can be queried multiple times.
    """
    complaints_config = load_complaints_config()

    results_table_name = complaints_config['tables']['complaint_results_table']

    with conn.cursor() as cur:
        # Verify table exists and get total count
        try:
            cur.execute(
                f"""
                SELECT COUNT(*) 
                FROM {results_table_name}
                WHERE td_clusterid_kmeans = {cluster_id}
                """
            )
            total_in_cluster = cur.fetchone()[0]
            
            if total_in_cluster == 0:
                logger.warning(
                    "No complaints found in cluster %d in table %s",
                    cluster_id,
                    results_table_name,
                )
                metadata = {
                    "tool_name": "sql_search_retrieveComplaints",
                    "retrieval_parameters": {
                        "results_table_name": results_table_name,
                        "cluster_id": cluster_id,
                        "limit": limit,
                    },
                    "complaints_found": 0,
                }
                return create_response([], metadata)
        
        except Exception as e:
            logger.error(f"Error accessing table {results_table_name}: {e}")
            metadata = {
                "tool_name": "sql_search_retrieveComplaints",
                "error": f"Table {results_table_name} not found or inaccessible. Make sure to run clustering analysis first.",
                "retrieval_parameters": {
                    "results_table_name": results_table_name,
                    "cluster_id": cluster_id,
                },
            }
            return create_response([], metadata)
        
        # Retrieve all complaints from the specified cluster
        top_clause = f"TOP {limit}" if limit else ""
        
        cur.execute(
            f"""
            SELECT {top_clause} *
            FROM {results_table_name}
            WHERE td_clusterid_kmeans = {cluster_id}
            ORDER BY id DESC
            """
        )
        
        data = rows_to_json(cur.description, cur.fetchall())
        
        # Get cluster statistics
        cur.execute(
            f"""
            SELECT
                COUNT(*) AS total_in_cluster,
                AVG(overall_silhouette_score) AS avg_silhouette
            FROM {results_table_name}
            WHERE td_clusterid_kmeans = {cluster_id}
            """
        )
        cluster_stats = cur.fetchone()
        avg_silhouette = float(cluster_stats[1]) if cluster_stats and cluster_stats[1] else 0.0
        
        # Get summary of all clusters in the table
        cur.execute(
            f"""
            SELECT
                td_clusterid_kmeans,
                COUNT(*) AS complaints_in_cluster
            FROM {results_table_name}
            GROUP BY td_clusterid_kmeans
            ORDER BY td_clusterid_kmeans
            """
        )
        all_clusters_summary = rows_to_json(cur.description, cur.fetchall())
    
    metadata = {
        "tool_name": "sql_search_retrieveComplaints",
        "retrieval_parameters": {
            "results_table_name": results_table_name,
            "cluster_id": cluster_id,
            "limit": limit,
        },
        "cluster_statistics": {
            "cluster_id": cluster_id,
            "total_complaints_in_cluster": total_in_cluster,
            "average_silhouette_score": avg_silhouette,
            "complaints_returned": len(data),
        },
        "all_clusters_summary": all_clusters_summary,
    }
    
    logger.info(
        "Retrieved %d complaints from cluster %d (total in cluster: %d) from table %s",
        len(data),
        cluster_id,
        total_in_cluster,
        results_table_name,
    )
    
    return create_response(data, metadata)

