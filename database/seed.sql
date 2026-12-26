-- Idempotent PostgreSQL reference seed. The Flask CLI generates project transactions.
BEGIN;
INSERT INTO roles (code, name) VALUES
('super_admin', 'Super Admin'),
('company_admin', 'Company Admin'),
('company_analyst', 'Company Analyst'),
('company_viewer', 'Company Viewer')
ON CONFLICT (code) DO NOTHING;

INSERT INTO companies (name, code, industry, company_type, currency, active, sample, created_at, modified_at) VALUES
('Amazon', 'AMAZON', 'Retail', 'Retailer', 'INR', TRUE, TRUE, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP),
('Flipkart', 'FLIPKART', 'Retail', 'Retailer', 'INR', TRUE, TRUE, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP),
('Myntra', 'MYNTRA', 'Retail', 'Retailer', 'INR', TRUE, TRUE, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP),
('Zudio', 'ZUDIO', 'Retail', 'Retailer', 'INR', TRUE, TRUE, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP),
('Meesho', 'MEESHO', 'Retail', 'Retailer', 'INR', TRUE, TRUE, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP),
('AJIO', 'AJIO', 'Retail', 'Retailer', 'INR', TRUE, TRUE, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP),
('Reliance Trends', 'RELIANCE-TRENDS', 'Retail', 'Retailer', 'INR', TRUE, TRUE, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)
ON CONFLICT (code) DO NOTHING;
COMMIT;
