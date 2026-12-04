-- Run this file using a restricted MySQL account with CREATE privileges.
-- The application account only needs SELECT and INSERT on these tables.
CREATE TABLE IF NOT EXISTS users (
    id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
    username VARCHAR(60) NOT NULL,
    email VARCHAR(254) NOT NULL,
    password_hash VARCHAR(255) NOT NULL,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    account_status ENUM('active','disabled') NOT NULL DEFAULT 'active',
    PRIMARY KEY (id),
    UNIQUE KEY uq_users_email (email)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS cases (
    id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
    case_reference VARCHAR(120) NOT NULL,
    user_id BIGINT UNSIGNED NOT NULL,
    case_title VARCHAR(200) NULL,
    context_note_ciphertext MEDIUMBLOB NULL,
    platform VARCHAR(200) NULL,
    incident_date DATE NULL,
    bundle_fingerprint CHAR(66) CHARACTER SET ascii COLLATE ascii_bin NOT NULL,
    blockchain_transaction_hash CHAR(66) CHARACTER SET ascii COLLATE ascii_general_ci NULL,
    blockchain_network VARCHAR(40) NULL,
    blockchain_chain_id BIGINT UNSIGNED NULL,
    wallet_address CHAR(42) CHARACTER SET ascii COLLATE ascii_bin NULL,
    blockchain_timestamp DATETIME(6) NULL,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    case_status ENUM('sealed','archived') NOT NULL DEFAULT 'sealed',
    PRIMARY KEY (id),
    UNIQUE KEY uq_cases_user_reference (user_id, case_reference),
    UNIQUE KEY uq_cases_transaction (blockchain_transaction_hash),
    KEY ix_cases_user_created (user_id, created_at),
    CONSTRAINT fk_cases_user FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS evidence_records (
    id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
    case_id BIGINT UNSIGNED NOT NULL,
    expected_filename VARCHAR(1024) NOT NULL,
    expected_sha256 CHAR(66) CHARACTER SET ascii COLLATE ascii_bin NOT NULL,
    file_size BIGINT UNSIGNED NULL,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (id),
    KEY ix_evidence_case (case_id),
    CONSTRAINT fk_evidence_case FOREIGN KEY (case_id) REFERENCES cases(id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS verification_history (
    id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
    case_id BIGINT UNSIGNED NOT NULL,
    user_id BIGINT UNSIGNED NOT NULL,
    verification_reference VARCHAR(40) NULL,
    verification_timestamp TIMESTAMP(6) NULL DEFAULT CURRENT_TIMESTAMP(6),
    overall_result ENUM('FULL MATCH','PARTIAL MATCH','NO MATCH') NULL,
    bundle_fingerprint_checked CHAR(66) CHARACTER SET ascii COLLATE ascii_bin NULL,
    blockchain_verification_status ENUM('verified','not verified') NULL,
    individual_evidence_results JSON NULL,
    source_data JSON NULL,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (id),
    UNIQUE KEY uq_verification_reference (verification_reference),
    KEY ix_verifications_case_date (case_id, verification_timestamp),
    KEY ix_verifications_user_case (user_id, case_id),
    CONSTRAINT fk_verifications_case FOREIGN KEY (case_id) REFERENCES cases(id) ON DELETE CASCADE,
    CONSTRAINT fk_verifications_user FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
