-- =====================================================================
-- Base télécom de démonstration pour le projet NL-to-SQL
-- Cœur : IBM Telco Customer Churn (7 043 clients fictifs, données d'exemple IBM, Apache 2.0)
-- Extensions synthétiques reproductibles : facturation, usage, support, réseau
-- Date de photographie (snapshot) des données : 2025-12-31
-- =====================================================================

CREATE SCHEMA ref;
CREATE SCHEMA catalog;
CREATE SCHEMA crm;
CREATE SCHEMA billing;
CREATE SCHEMA usage;
CREATE SCHEMA support;
CREATE SCHEMA network;

COMMENT ON SCHEMA ref     IS 'Référentiels : régions (provinces) desservies';
COMMENT ON SCHEMA catalog IS 'Catalogue des forfaits mobile et Internet fixe';
COMMENT ON SCHEMA crm     IS 'Clients, contrats, services souscrits et abonnements (cœur IBM Telco Churn)';
COMMENT ON SCHEMA billing IS 'Factures mensuelles et paiements (source de vérité du chiffre d''affaires)';
COMMENT ON SCHEMA usage   IS 'Consommation mensuelle des clients (data, voix, SMS)';
COMMENT ON SCHEMA support IS 'Tickets et réclamations du service client';
COMMENT ON SCHEMA network IS 'Sites radio, incidents réseau et investissements d''infrastructure';

-- ---------------------------------------------------------------------
-- ref
-- ---------------------------------------------------------------------
CREATE TABLE ref.regions (
    region_id    smallint PRIMARY KEY,
    region_name  text NOT NULL UNIQUE,
    chief_town   text NOT NULL,
    population   integer NOT NULL CHECK (population > 0),
    area_km2     integer NOT NULL CHECK (area_km2 > 0)
);
COMMENT ON TABLE  ref.regions IS 'Provinces desservies par l''opérateur';
COMMENT ON COLUMN ref.regions.region_name IS 'Nom de la province';
COMMENT ON COLUMN ref.regions.chief_town  IS 'Chef-lieu de la province';
COMMENT ON COLUMN ref.regions.population  IS 'Population estimée (habitants)';

-- ---------------------------------------------------------------------
-- catalog
-- ---------------------------------------------------------------------
CREATE TABLE catalog.plans (
    plan_id            smallint PRIMARY KEY,
    plan_name          text NOT NULL UNIQUE,
    plan_type          text NOT NULL CHECK (plan_type IN ('mobile', 'broadband')),
    technology         text NOT NULL CHECK (technology IN ('4G', '5G', 'DSL', 'Fiber optic')),
    monthly_price_usd  numeric(8,2) NOT NULL CHECK (monthly_price_usd > 0),
    data_allowance_gb  numeric(8,1) CHECK (data_allowance_gb > 0),
    launch_date        date NOT NULL
);
COMMENT ON TABLE  catalog.plans IS 'Forfaits commercialisés : mobile (4G/5G) ou Internet fixe (DSL/fibre)';
COMMENT ON COLUMN catalog.plans.plan_type IS 'mobile = forfait mobile ; broadband = Internet fixe';
COMMENT ON COLUMN catalog.plans.data_allowance_gb IS 'Volume data inclus par mois en Go ; NULL = illimité';

-- ---------------------------------------------------------------------
-- crm (données IBM Telco Customer Churn)
-- ---------------------------------------------------------------------
CREATE TABLE crm.customers (
    customer_id     text PRIMARY KEY,
    gender          text NOT NULL CHECK (gender IN ('Female', 'Male')),
    senior_citizen  boolean NOT NULL,
    has_partner     boolean NOT NULL,
    has_dependents  boolean NOT NULL,
    region_id       smallint NOT NULL REFERENCES ref.regions,
    signup_date     date NOT NULL,
    tenure_months   smallint NOT NULL CHECK (tenure_months >= 0),
    status          text NOT NULL CHECK (status IN ('active', 'churned')),
    churn_date      date,
    CHECK ((status = 'churned') = (churn_date IS NOT NULL))
);
COMMENT ON TABLE  crm.customers IS 'Clients de l''opérateur (données brutes IBM Telco Customer Churn). Pour actif, dormant, perdu ou les segments, utiliser kpi.v_customers (règles de l''opérateur)';
COMMENT ON COLUMN crm.customers.senior_citizen IS 'Client de 65 ans ou plus';
COMMENT ON COLUMN crm.customers.tenure_months  IS 'Ancienneté en mois (au 2025-12-31, ou à la date de résiliation)';
COMMENT ON COLUMN crm.customers.status         IS 'Statut brut du contrat (active ou churned). Ne pas l''utiliser pour le churn : voir kpi.v_customers et kpi.v_lost_customers';
COMMENT ON COLUMN crm.customers.churn_date     IS 'Date brute de résiliation du contrat. Pour la date de perte selon les règles : kpi.v_lost_customers.lost_date';

CREATE TABLE crm.contracts (
    contract_id        integer PRIMARY KEY,
    customer_id        text NOT NULL UNIQUE REFERENCES crm.customers,
    contract_type      text NOT NULL CHECK (contract_type IN ('Month-to-month', 'One year', 'Two year')),
    paperless_billing  boolean NOT NULL,
    payment_method     text NOT NULL CHECK (payment_method IN
                         ('Electronic check', 'Mailed check', 'Bank transfer (automatic)', 'Credit card (automatic)')),
    monthly_charges    numeric(8,2) NOT NULL CHECK (monthly_charges > 0),
    total_charges      numeric(10,2),
    start_date         date NOT NULL,
    end_date           date
);
COMMENT ON TABLE  crm.contracts IS 'Contrat de chaque client : engagement, mode de paiement et montants facturés';
COMMENT ON COLUMN crm.contracts.contract_type   IS 'Month-to-month (sans engagement), One year ou Two year';
COMMENT ON COLUMN crm.contracts.monthly_charges IS 'Montant mensuel facturé en USD';
COMMENT ON COLUMN crm.contracts.total_charges   IS 'Total facturé depuis le début du contrat en USD ; NULL pour les nouveaux clients (ancienneté 0)';
COMMENT ON COLUMN crm.contracts.end_date        IS 'Date de fin (résiliation) ; NULL si le contrat est en cours';

CREATE TABLE crm.customer_services (
    customer_id        text PRIMARY KEY REFERENCES crm.customers,
    phone_service      boolean NOT NULL,
    multiple_lines     boolean,
    internet_service   text NOT NULL CHECK (internet_service IN ('DSL', 'Fiber optic', 'None')),
    online_security    boolean,
    online_backup      boolean,
    device_protection  boolean,
    tech_support       boolean,
    streaming_tv       boolean,
    streaming_movies   boolean
);
COMMENT ON TABLE  crm.customer_services IS 'Services souscrits par client (téléphonie, Internet et options)';
COMMENT ON COLUMN crm.customer_services.multiple_lines   IS 'Plusieurs lignes ; NULL si le client n''a pas de téléphonie';
COMMENT ON COLUMN crm.customer_services.internet_service IS 'DSL, Fiber optic, ou None (pas d''Internet)';
COMMENT ON COLUMN crm.customer_services.online_security  IS 'Option sécurité en ligne ; NULL si pas d''Internet (idem pour les autres options Internet)';

CREATE TABLE crm.subscriptions (
    subscription_id  integer PRIMARY KEY,
    customer_id      text NOT NULL REFERENCES crm.customers,
    plan_id          smallint NOT NULL REFERENCES catalog.plans,
    msisdn           text UNIQUE,
    start_date       date NOT NULL,
    end_date         date,
    status           text NOT NULL CHECK (status IN ('active', 'terminated'))
);
COMMENT ON TABLE  crm.subscriptions IS 'Lignes et accès souscrits : une ligne par forfait mobile ou accès Internet';
COMMENT ON COLUMN crm.subscriptions.msisdn IS 'Numéro de téléphone (lignes mobiles uniquement)';

-- ---------------------------------------------------------------------
-- billing
-- ---------------------------------------------------------------------
CREATE TABLE billing.invoices (
    invoice_id     integer PRIMARY KEY,
    customer_id    text NOT NULL REFERENCES crm.customers,
    billing_month  date NOT NULL CHECK (extract(day FROM billing_month) = 1),
    amount_usd     numeric(8,2) NOT NULL CHECK (amount_usd >= 0),
    issue_date     date NOT NULL,
    due_date       date NOT NULL,
    status         text NOT NULL CHECK (status IN ('paid', 'paid_late', 'unpaid')),
    UNIQUE (customer_id, billing_month)
);
COMMENT ON TABLE  billing.invoices IS 'Factures mensuelles brutes (janvier 2024 à décembre 2025). Pour le chiffre d''affaires, l''ARPU et les retards, utiliser kpi.v_customer_monthly_revenue et kpi.v_invoices (règles de l''opérateur)';
COMMENT ON COLUMN billing.invoices.billing_month IS 'Mois facturé (premier jour du mois)';
COMMENT ON COLUMN billing.invoices.status        IS 'Statut brut (paid, paid_late, unpaid) sans délai de grâce. Pour les retards et impayés selon les règles : kpi.v_invoices';

CREATE TABLE billing.payments (
    payment_id      integer PRIMARY KEY,
    invoice_id      integer NOT NULL UNIQUE REFERENCES billing.invoices,
    payment_date    date NOT NULL,
    amount_usd      numeric(8,2) NOT NULL CHECK (amount_usd > 0),
    payment_method  text NOT NULL
);
COMMENT ON TABLE billing.payments IS 'Paiements reçus (un paiement par facture payée)';

-- ---------------------------------------------------------------------
-- usage
-- ---------------------------------------------------------------------
CREATE TABLE usage.monthly_usage (
    customer_id      text NOT NULL REFERENCES crm.customers,
    usage_month      date NOT NULL CHECK (extract(day FROM usage_month) = 1),
    data_gb          numeric(8,2) NOT NULL CHECK (data_gb >= 0),
    voice_minutes    integer NOT NULL CHECK (voice_minutes >= 0),
    sms_count        integer NOT NULL CHECK (sms_count >= 0),
    roaming_data_gb  numeric(8,2) NOT NULL DEFAULT 0 CHECK (roaming_data_gb >= 0),
    PRIMARY KEY (customer_id, usage_month)
);
COMMENT ON TABLE  usage.monthly_usage IS 'Consommation mensuelle par client (janvier 2024 à décembre 2025)';
COMMENT ON COLUMN usage.monthly_usage.data_gb IS 'Data consommée dans le mois, en Go (mobile + fixe)';

-- ---------------------------------------------------------------------
-- support
-- ---------------------------------------------------------------------
CREATE TABLE support.tickets (
    ticket_id           integer PRIMARY KEY,
    customer_id         text NOT NULL REFERENCES crm.customers,
    opened_at           timestamp NOT NULL,
    closed_at           timestamp,
    category            text NOT NULL CHECK (category IN ('billing', 'network', 'technical', 'commercial', 'cancellation')),
    channel             text NOT NULL CHECK (channel IN ('call_center', 'shop', 'mobile_app', 'web')),
    priority            text NOT NULL CHECK (priority IN ('low', 'medium', 'high')),
    satisfaction_score  smallint CHECK (satisfaction_score BETWEEN 1 AND 5),
    CHECK (closed_at IS NULL OR closed_at >= opened_at)
);
COMMENT ON TABLE  support.tickets IS 'Tickets et réclamations clients (2024-2025)';
COMMENT ON COLUMN support.tickets.category IS 'billing (facturation), network (réseau), technical (technique), commercial, cancellation (demande de résiliation)';
COMMENT ON COLUMN support.tickets.closed_at IS 'Date de clôture ; NULL si le ticket est encore ouvert';
COMMENT ON COLUMN support.tickets.satisfaction_score IS 'Note de satisfaction de 1 à 5 après clôture ; NULL si non renseignée';

-- ---------------------------------------------------------------------
-- network
-- ---------------------------------------------------------------------
CREATE TABLE network.sites (
    site_id             integer PRIMARY KEY,
    site_code           text NOT NULL UNIQUE,
    region_id           smallint NOT NULL REFERENCES ref.regions,
    technology          text NOT NULL CHECK (technology IN ('2G', '3G', '4G', '5G')),
    commissioning_date  date NOT NULL,
    status              text NOT NULL CHECK (status IN ('active', 'maintenance', 'decommissioned'))
);
COMMENT ON TABLE  network.sites IS 'Sites radio (antennes / pylônes) par province et technologie la plus avancée';
COMMENT ON COLUMN network.sites.commissioning_date IS 'Date de mise en service';

CREATE TABLE network.incidents (
    incident_id         integer PRIMARY KEY,
    site_id             integer NOT NULL REFERENCES network.sites,
    started_at          timestamp NOT NULL,
    resolved_at         timestamp,
    severity            text NOT NULL CHECK (severity IN ('minor', 'major', 'critical')),
    cause               text NOT NULL CHECK (cause IN ('power_outage', 'fiber_cut', 'equipment_failure', 'weather', 'vandalism')),
    customers_impacted  integer NOT NULL CHECK (customers_impacted >= 0),
    CHECK (resolved_at IS NULL OR resolved_at >= started_at)
);
COMMENT ON TABLE  network.incidents IS 'Incidents réseau sur les sites (2024-2025)';
COMMENT ON COLUMN network.incidents.resolved_at IS 'Fin de l''incident ; NULL si toujours en cours';

CREATE TABLE network.investments (
    investment_id    integer PRIMARY KEY,
    region_id        smallint NOT NULL REFERENCES ref.regions,
    investment_date  date NOT NULL,
    technology       text NOT NULL CHECK (technology IN ('3G', '4G', '5G', 'Fiber optic')),
    category         text NOT NULL CHECK (category IN ('new_sites', 'upgrade', 'backbone', 'maintenance')),
    amount_usd       numeric(14,2) NOT NULL CHECK (amount_usd > 0)
);
COMMENT ON TABLE  network.investments IS 'Investissements d''infrastructure réseau par province (2020-2025), en USD';
COMMENT ON COLUMN network.investments.category IS 'new_sites (nouveaux sites), upgrade (modernisation), backbone (fibre de transport), maintenance';

-- Index utiles aux requêtes analytiques
CREATE INDEX ON crm.customers (region_id);
CREATE INDEX ON crm.customers (churn_date);
CREATE INDEX ON crm.subscriptions (customer_id);
CREATE INDEX ON billing.invoices (billing_month);
CREATE INDEX ON billing.invoices (customer_id);
CREATE INDEX ON usage.monthly_usage (usage_month);
CREATE INDEX ON support.tickets (customer_id);
CREATE INDEX ON support.tickets (opened_at);
CREATE INDEX ON network.sites (region_id);
CREATE INDEX ON network.incidents (site_id);
CREATE INDEX ON network.investments (region_id);
