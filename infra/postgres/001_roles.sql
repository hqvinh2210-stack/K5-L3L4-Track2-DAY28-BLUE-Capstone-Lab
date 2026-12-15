\set ON_ERROR_STOP on
\getenv cdc_pwd CDC_PASSWORD
\getenv ingest_pwd INGEST_DB_PASSWORD
\getenv read_pwd READ_DB_PASSWORD
\getenv app_pwd APP_DB_PASSWORD
\getenv airflow_pwd AIRFLOW_DB_PASSWORD
\getenv litellm_pwd LITELLM_DB_PASSWORD
\getenv langfuse_pwd LANGFUSE_DB_PASSWORD
\getenv agent_pwd AGENT_DB_PASSWORD
CREATE ROLE cdc LOGIN REPLICATION PASSWORD :'cdc_pwd';
CREATE ROLE ingest LOGIN PASSWORD :'ingest_pwd';
CREATE ROLE mcp_reader LOGIN PASSWORD :'read_pwd';
CREATE ROLE agent_app LOGIN PASSWORD :'app_pwd';
CREATE ROLE airflow LOGIN PASSWORD :'airflow_pwd';
CREATE ROLE litellm LOGIN PASSWORD :'litellm_pwd';
CREATE ROLE langfuse LOGIN PASSWORD :'langfuse_pwd';
CREATE ROLE agent_state LOGIN PASSWORD :'agent_pwd';
CREATE DATABASE airflow OWNER airflow;
CREATE DATABASE litellm OWNER litellm;
CREATE DATABASE langfuse OWNER langfuse;
CREATE DATABASE agent OWNER agent_state;
REVOKE CONNECT ON DATABASE capstone, airflow, litellm, langfuse, agent FROM PUBLIC;
GRANT CONNECT ON DATABASE capstone TO cdc, ingest, mcp_reader, agent_app;
CREATE EXTENSION IF NOT EXISTS vector;
