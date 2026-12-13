--liquibase formatted sql

--changeset learnova:0000-create-schema
CREATE SCHEMA IF NOT EXISTS ${dbSchema};
--rollback DROP SCHEMA IF EXISTS ${dbSchema} CASCADE;
