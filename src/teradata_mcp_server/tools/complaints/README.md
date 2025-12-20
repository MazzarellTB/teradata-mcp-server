# CFPB Complaints Setup Guide

This guide describes how to set up a Python virtual environment and run the CFPB complaints data loader script.

## Overview

The `complaints_setup.py` script loads Consumer Financial Protection Bureau (CFPB) complaint data into Teradata Vantage, creates embeddings using ONNX models, and prepares the data for clustering analysis.

## Prerequisites

Before starting, ensure you have:

- **Python 3.11 or higher** installed
- **Access to a Teradata Vantage system** with:
  - Database credentials (hostname, username, password)
  - Required permissions to create/drop tables
  - `mldb.ONNXEmbeddings` function available
  - `byom_extended_universe.ChunkText` function available
- **CFPB complaints CSV file** (`cfpb_complaints.csv`)

## Step 1: Create a Virtual Environment

Create and activate a Python virtual environment:

### On macOS/Linux:

```bash
# Navigate to the complaints directory
cd src/teradata_mcp_server/tools/complaints

# Create virtual environment
python3 -m venv venv

# Activate the virtual environment
source venv/bin/activate
```

### On Windows:

```bash
# Navigate to the complaints directory
cd src\teradata_mcp_server\tools\complaints

# Create virtual environment
python -m venv venv

# Activate the virtual environment
venv\Scripts\activate
```

You should see `(venv)` in your terminal prompt, indicating the virtual environment is active.

## Step 2: Install Dependencies

With the virtual environment activated, install the required packages:

```bash
# Upgrade pip first
pip install --upgrade pip

# Install core dependencies
pip install pandas teradatasql teradataml huggingface-hub

# Optional: Install specific versions if needed
# pip install pandas>=2.0.0 teradatasql>=20.0.0.0 teradataml>=20.0.0.7 huggingface-hub>=0.20.0
```

### Required Packages:

- **pandas**: Data manipulation and CSV processing
- **teradatasql**: Teradata SQL driver for Python
- **teradataml**: Teradata Machine Learning library
- **huggingface-hub**: Download embedding models from HuggingFace

## Step 3: Configure the Script

Edit `complaints_setup.py` and update the connection parameters (lines 14-16):

```python
hostname = "your-teradata-hostname.com"
username = "YOUR_USERNAME"
password = "YOUR_PASSWORD"
```

### Configuration Variables:

You can also modify these settings as needed:

- `csv_file` (line 19): Path to your CFPB complaints CSV file
- `schema` (line 20): Target database schema
- `table_name` (line 21): Name for the complaints table
- `chunk_size` (line 131): Number of rows to process at once (default: 50,000)
- `model_name` (line 171): Embedding model name (default: "bge-m3")
- `number_dimensions_output` (line 172): Embedding dimensions (default: 1024)

## Step 4: Prepare the Data

Ensure your `cfpb_complaints.csv` file is in the same directory as the script, or update the `csv_file` path in the configuration.

The CSV should contain these columns:
- Date received
- Product
- Sub-product
- Issue
- Sub-issue
- Consumer complaint narrative
- Company public response
- Company
- State
- ZIP code
- Tags
- Consumer consent provided?
- Submitted via
- Date sent to company
- Company response to consumer
- Timely response?
- Consumer disputed?
- Complaint ID

## Step 5: Run the Setup Script

With the virtual environment activated and dependencies installed:

```bash
python complaints_setup.py
```

### What the Script Does:

1. **Loads CSV data** into Teradata using batch inserts
2. **Downloads embedding models** from HuggingFace (bge-m3)
3. **Creates model tables** for embeddings and tokenizers
4. **Chunks complaint text** for embedding generation
5. **Generates embeddings** using ONNX models
6. **Creates embedding store table** for vector search

### Expected Output:

```
================================================================================
CFPB Complaints Direct SQL Load Utility
================================================================================

CSV File: cfpb_complaints.csv
File Size: X.XX MB

Connecting to Teradata...
✓ Connected successfully!

Dropping table SCHEMA.cfpb_complaints if exists...
✓ Table dropped.

Creating table SCHEMA.cfpb_complaints...
✓ Table created successfully.

Loading CSV in chunks using direct SQL INSERT...
(This may take several minutes for large files...)

  Inserting chunk 1 (50,000 rows)...
  ✓ Chunk 1 inserted. Total rows: 50,000
  ...

✓ All data committed! Total: XXX,XXX rows

Verification: Table contains XXX,XXX rows

✓ Input chunk table created successfully.
✓ Output table created successfully.
✓ Teradata connection closed.
```

## Step 6: Deactivate Virtual Environment

When finished, deactivate the virtual environment:

```bash
deactivate
```

## Troubleshooting

### Import Errors

If you see `ModuleNotFoundError`, ensure:
- Virtual environment is activated (you see `(venv)` in prompt)
- All dependencies are installed: `pip list` to verify

### Connection Errors

If Teradata connection fails:
- Verify hostname, username, and password are correct
- Check network connectivity to Teradata server
- Ensure your user has necessary database permissions

### Memory Issues

If processing large CSV files causes memory errors:
- Reduce `chunk_size` in the script (line 131)
- Process smaller subsets of data first

### Model Download Issues

If HuggingFace model download fails:
- Check internet connectivity
- Verify the model name is correct
- Try downloading manually: `huggingface-cli download Teradata/bge-m3`

### Permission Errors

If you get database permission errors:
- Ensure your user has CREATE TABLE privileges
- Verify the schema exists and you have access
- Check if `mldb` and `byom_extended_universe` databases are accessible

## Tables Created

The script creates the following tables in your schema:

1. **cfpb_complaints**: Main complaints data table
2. **cfpb_embeddings_models**: ONNX embedding models
3. **cfpb_embeddings_tokenizers**: Tokenizer models
4. **cfpb_complaints_chunks**: Chunked complaint text
5. **cfpb_complaints_embeddings_store**: Generated embeddings for vector search

## Next Steps

After setup completes successfully:

1. Use the `complaints_tools.py` functions for analysis
2. Run clustering analysis on complaints
3. Perform semantic search on complaint narratives
4. Generate insights and remediation recommendations

## Additional Resources

- [Teradata Vantage Documentation](https://docs.teradata.com/)
- [teradataml Documentation](https://docs.teradata.com/r/Teradata-VantageCloud-Lake/Machine-Learning-Engine-Analytic-Functions)
- [HuggingFace Models](https://huggingface.co/Teradata)

## Support

For issues or questions:
- Check the main repository README
- Review Teradata MCP Server documentation
- Submit issues to the GitHub repository
