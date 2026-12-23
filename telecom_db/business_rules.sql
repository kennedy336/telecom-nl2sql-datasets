-- =============================================================================
-- Règles métier paramétrables et vues KPI
--
-- Les définitions qui changent d'un opérateur à l'autre (client actif, client
-- perdu, base du taux de churn, chiffre d'affaires, ARPU, retard de paiement,
-- segments, SLA, satisfaction, incident long) ne sont écrites dans aucune
-- requête : elles sont lues dans rules.business_rules et appliquées par les vues
-- du schéma kpi. Chaque opérateur modifie la colonne « value » ; les requêtes
-- restent les mêmes.
--
-- Les valeurs par défaut reproduisent les définitions historiques du projet.
-- =============================================================================

CREATE SCHEMA rules;
COMMENT ON SCHEMA rules IS 'Règles métier modifiables par chaque opérateur (définitions des KPI).';

CREATE TABLE rules.business_rules (
    rule_key        text PRIMARY KEY CHECK (rule_key ~ '^[a-z]+\.[a-z_]+$'),
    domain          text NOT NULL CHECK (domain IN ('general', 'customers', 'churn', 'revenue', 'billing',
                                                     'segmentation', 'support', 'network')),
    value_type      text NOT NULL CHECK (value_type IN ('integer', 'numeric', 'boolean', 'date', 'choice')),
    value           text NOT NULL,
    allowed_values  text[],
    min_value       numeric,
    max_value       numeric,
    unit            text,
    label_fr        text NOT NULL,
    description_fr  text NOT NULL,
    default_value   text NOT NULL,
    updated_at      timestamptz NOT NULL DEFAULT now(),
    updated_by      text NOT NULL DEFAULT current_user,
    CONSTRAINT valid_choice  CHECK (value_type <> 'choice'  OR value = ANY (allowed_values)),
    CONSTRAINT valid_boolean CHECK (value_type <> 'boolean' OR value IN ('true', 'false')),
    CONSTRAINT valid_integer CHECK (value_type <> 'integer' OR value ~ '^[0-9]+$'),
    CONSTRAINT valid_numeric CHECK (value_type <> 'numeric' OR value ~ '^[0-9]+(\.[0-9]+)?$'),
    CONSTRAINT valid_date    CHECK (value_type <> 'date'    OR value ~ '^[0-9]{4}-[0-9]{2}-[0-9]{2}$')
);

COMMENT ON TABLE rules.business_rules IS
    'Une ligne par règle métier. Seule la colonne value se modifie ; les vues kpi.* l''appliquent aussitôt.';
COMMENT ON COLUMN rules.business_rules.rule_key IS 'Identifiant stable de la règle (domaine.nom).';
COMMENT ON COLUMN rules.business_rules.value IS 'Valeur en vigueur, au format texte, contrôlée selon value_type.';
COMMENT ON COLUMN rules.business_rules.default_value IS 'Valeur livrée par défaut (définition historique du projet).';

-- Historique de chaque modification (audit)
CREATE TABLE rules.business_rules_history (
    history_id   bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    rule_key     text NOT NULL REFERENCES rules.business_rules (rule_key),
    old_value    text,
    new_value    text NOT NULL,
    changed_at   timestamptz NOT NULL DEFAULT now(),
    changed_by   text NOT NULL DEFAULT current_user
);
COMMENT ON TABLE rules.business_rules_history IS 'Journal des changements de règles métier.';

CREATE FUNCTION rules.on_rule_change() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF TG_OP = 'DELETE' THEN
        RAISE EXCEPTION 'Une règle métier ne se supprime pas : remettez sa valeur par défaut (%).', OLD.default_value;
    END IF;
    IF NEW.value_type IN ('integer', 'numeric')
       AND ((NEW.min_value IS NOT NULL AND NEW.value::numeric < NEW.min_value)
         OR (NEW.max_value IS NOT NULL AND NEW.value::numeric > NEW.max_value)) THEN
        RAISE EXCEPTION 'Valeur % hors limites [%, %] pour %', NEW.value, NEW.min_value, NEW.max_value, NEW.rule_key;
    END IF;
    IF TG_OP = 'UPDATE' THEN
        NEW.updated_at := now();
        NEW.updated_by := current_user;
        IF NEW.value IS DISTINCT FROM OLD.value THEN
            INSERT INTO rules.business_rules_history (rule_key, old_value, new_value) VALUES (NEW.rule_key, OLD.value, NEW.value);
        END IF;
    END IF;
    RETURN NEW;
END $$;

CREATE TRIGGER business_rules_change BEFORE INSERT OR UPDATE OR DELETE ON rules.business_rules
    FOR EACH ROW EXECUTE FUNCTION rules.on_rule_change();

INSERT INTO rules.business_rules
    (rule_key, domain, value_type, value, default_value, allowed_values, min_value, max_value, unit, label_fr, description_fr)
VALUES
('general.reference_date', 'general', 'date', '2025-12-31', '2025-12-31', NULL, NULL, NULL, 'date',
 'Date de référence',
 'Date « aujourd''hui » des indicateurs : un client perdu après cette date est encore client, une facture échue après n''est pas encore impayée.'),
('customers.dormancy_days', 'customers', 'integer', '90', '90', NULL, 30, 730, 'jours',
 'Délai de dormance',
 'Un client sous contrat sans aucune consommation (data, voix, SMS, itinérance) depuis ce nombre de jours est dormant.'),
('customers.dormant_counts_as_active', 'customers', 'boolean', 'true', 'true', NULL, NULL, NULL, NULL,
 'Dormants comptés comme actifs',
 'true : un client dormant reste un client actif ; false : seuls les clients ayant consommé récemment sont actifs.'),
('churn.include_silent', 'churn', 'boolean', 'false', 'false', NULL, NULL, NULL, NULL,
 'Churn silencieux',
 'true : un client inactif depuis churn.silent_after_days jours est compté comme perdu, même sans résiliation.'),
('churn.silent_after_days', 'churn', 'integer', '180', '180', NULL, 30, 730, 'jours',
 'Délai du churn silencieux',
 'Nombre de jours sans aucune consommation au-delà duquel un client est perdu (si churn.include_silent = true).'),
('churn.include_involuntary', 'churn', 'boolean', 'false', 'false', NULL, NULL, NULL, NULL,
 'Churn involontaire',
 'true : un client qui accumule churn.involuntary_unpaid_invoices factures impayées consécutives est compté comme perdu.'),
('churn.involuntary_unpaid_invoices', 'churn', 'integer', '2', '2', NULL, 1, 12, 'factures',
 'Impayés consécutifs avant perte',
 'Nombre de factures mensuelles impayées consécutives qui fait perdre le client (si churn.include_involuntary = true).'),
('churn.rate_base', 'churn', 'choice', 'present_during_period', 'present_during_period',
 ARRAY['present_during_period', 'present_at_start'], NULL, NULL, NULL,
 'Base du taux de churn',
 'present_during_period : clients présents à un moment de la période ; present_at_start : clients présents au début de la période.'),
('revenue.basis', 'revenue', 'choice', 'invoiced', 'invoiced', ARRAY['invoiced', 'collected'], NULL, NULL, NULL,
 'Base du chiffre d''affaires',
 'invoiced : montants facturés ; collected : montants effectivement encaissés pour chaque facture.'),
('revenue.tax_rate_pct', 'revenue', 'numeric', '0', '0', NULL, 0, 50, '%',
 'Taux de taxes inclus',
 'Taux de taxes contenu dans les montants facturés. Le chiffre d''affaires et l''ARPU sont calculés hors taxes : montant / (1 + taux / 100).'),
('revenue.arpu_exclude_inactive_months', 'revenue', 'boolean', 'false', 'false', NULL, NULL, NULL, NULL,
 'ARPU sur les seuls clients consommateurs',
 'true : le dénominateur de l''ARPU exclut les mois où le client n''a rien consommé ; false : tous les clients facturés comptent.'),
('billing.late_grace_days', 'billing', 'integer', '0', '0', NULL, 0, 60, 'jours',
 'Tolérance de paiement',
 'Une facture payée plus de ce nombre de jours après l''échéance est en retard.'),
('segmentation.tenure_new_max_months', 'segmentation', 'integer', '12', '12', NULL, 1, 120, 'mois',
 'Seuil « nouveau client »',
 'Un client dont l''ancienneté est inférieure à ce seuil est un nouveau client.'),
('segmentation.tenure_loyal_min_months', 'segmentation', 'integer', '36', '36', NULL, 1, 240, 'mois',
 'Seuil « client fidèle »',
 'Un client dont l''ancienneté dépasse ce seuil est un client fidèle ; entre les deux seuils, il est confirmé.'),
('segmentation.value_low_max_usd', 'segmentation', 'numeric', '35', '35', NULL, 0, 1000, 'USD/mois',
 'Seuil « faible valeur »',
 'Un client dont la facture mensuelle est inférieure à ce montant est de faible valeur.'),
('segmentation.value_high_min_usd', 'segmentation', 'numeric', '70', '70', NULL, 0, 1000, 'USD/mois',
 'Seuil « forte valeur »',
 'Un client dont la facture mensuelle dépasse ce montant est de forte valeur ; entre les deux seuils, il est de valeur moyenne.'),
('support.sla_high_hours', 'support', 'numeric', '24', '24', NULL, 1, 720, 'heures',
 'SLA priorité haute', 'Délai maximal de résolution d''un ticket de priorité haute.'),
('support.sla_medium_hours', 'support', 'numeric', '72', '72', NULL, 1, 720, 'heures',
 'SLA priorité moyenne', 'Délai maximal de résolution d''un ticket de priorité moyenne.'),
('support.sla_low_hours', 'support', 'numeric', '168', '168', NULL, 1, 2160, 'heures',
 'SLA priorité basse', 'Délai maximal de résolution d''un ticket de priorité basse.'),
('support.csat_min_score', 'support', 'integer', '4', '4', NULL, 1, 5, 'note sur 5',
 'Note minimale « satisfait »', 'Un ticket noté au moins à ce niveau compte comme client satisfait (CSAT).'),
('network.long_incident_hours', 'network', 'numeric', '24', '24', NULL, 1, 720, 'heures',
 'Seuil « incident long »', 'Un incident réseau qui dure au moins ce nombre d''heures est un incident long.');

-- Contrôles qui portent sur plusieurs règles à la fois
CREATE FUNCTION rules.check_consistency() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE
    v_new int; v_loyal int; v_low numeric; v_high numeric;
BEGIN
    SELECT max(value) FILTER (WHERE rule_key = 'segmentation.tenure_new_max_months')::int,
           max(value) FILTER (WHERE rule_key = 'segmentation.tenure_loyal_min_months')::int,
           max(value) FILTER (WHERE rule_key = 'segmentation.value_low_max_usd')::numeric,
           max(value) FILTER (WHERE rule_key = 'segmentation.value_high_min_usd')::numeric
      INTO v_new, v_loyal, v_low, v_high FROM rules.business_rules;
    IF v_new > v_loyal THEN
        RAISE EXCEPTION 'Le seuil « nouveau client » (% mois) dépasse le seuil « client fidèle » (% mois).', v_new, v_loyal;
    END IF;
    IF v_low > v_high THEN
        RAISE EXCEPTION 'Le seuil « faible valeur » (% USD) dépasse le seuil « forte valeur » (% USD).', v_low, v_high;
    END IF;
    RETURN NULL;
END $$;

CREATE TRIGGER business_rules_consistency AFTER INSERT OR UPDATE ON rules.business_rules
    FOR EACH STATEMENT EXECUTE FUNCTION rules.check_consistency();

-- Toutes les règles en vigueur sur une ligne, avec leur type SQL
CREATE VIEW rules.v_current AS
SELECT
    max(value) FILTER (WHERE rule_key = 'general.reference_date')::date                    AS reference_date,
    max(value) FILTER (WHERE rule_key = 'customers.dormancy_days')::int                    AS dormancy_days,
    max(value) FILTER (WHERE rule_key = 'customers.dormant_counts_as_active')::boolean     AS dormant_counts_as_active,
    max(value) FILTER (WHERE rule_key = 'churn.include_silent')::boolean                   AS churn_include_silent,
    max(value) FILTER (WHERE rule_key = 'churn.silent_after_days')::int                    AS churn_silent_after_days,
    max(value) FILTER (WHERE rule_key = 'churn.include_involuntary')::boolean              AS churn_include_involuntary,
    max(value) FILTER (WHERE rule_key = 'churn.involuntary_unpaid_invoices')::int          AS churn_involuntary_unpaid_invoices,
    max(value) FILTER (WHERE rule_key = 'churn.rate_base')                                 AS churn_rate_base,
    max(value) FILTER (WHERE rule_key = 'revenue.basis')                                   AS revenue_basis,
    max(value) FILTER (WHERE rule_key = 'revenue.tax_rate_pct')::numeric                   AS revenue_tax_rate_pct,
    max(value) FILTER (WHERE rule_key = 'revenue.arpu_exclude_inactive_months')::boolean   AS arpu_exclude_inactive_months,
    max(value) FILTER (WHERE rule_key = 'billing.late_grace_days')::int                    AS late_grace_days,
    max(value) FILTER (WHERE rule_key = 'segmentation.tenure_new_max_months')::int         AS tenure_new_max_months,
    max(value) FILTER (WHERE rule_key = 'segmentation.tenure_loyal_min_months')::int       AS tenure_loyal_min_months,
    max(value) FILTER (WHERE rule_key = 'segmentation.value_low_max_usd')::numeric         AS value_low_max_usd,
    max(value) FILTER (WHERE rule_key = 'segmentation.value_high_min_usd')::numeric        AS value_high_min_usd,
    max(value) FILTER (WHERE rule_key = 'support.sla_high_hours')::numeric                 AS sla_high_hours,
    max(value) FILTER (WHERE rule_key = 'support.sla_medium_hours')::numeric               AS sla_medium_hours,
    max(value) FILTER (WHERE rule_key = 'support.sla_low_hours')::numeric                  AS sla_low_hours,
    max(value) FILTER (WHERE rule_key = 'support.csat_min_score')::int                     AS csat_min_score,
    max(value) FILTER (WHERE rule_key = 'network.long_incident_hours')::numeric            AS long_incident_hours
FROM rules.business_rules;
COMMENT ON VIEW rules.v_current IS 'Les règles métier en vigueur, une colonne typée par règle (une seule ligne).';

-- =============================================================================
-- Vues KPI : les seules à utiliser pour les notions définies par des règles
-- =============================================================================
CREATE SCHEMA kpi;
COMMENT ON SCHEMA kpi IS 'Vues métier calculées selon rules.business_rules (clients actifs, perdus, CA, ARPU…).';

-- Activité : dernier mois avec une consommation
CREATE VIEW kpi.v_customer_activity AS
SELECT c.customer_id,
       la.last_activity_month,
       r.reference_date - ((la.last_activity_month + interval '1 month')::date - 1) AS days_since_activity
FROM crm.customers c
CROSS JOIN rules.v_current r
LEFT JOIN LATERAL (
    SELECT max(u.usage_month) AS last_activity_month
    FROM usage.monthly_usage u
    WHERE u.customer_id = c.customer_id AND u.usage_month <= r.reference_date
      AND (u.data_gb > 0 OR u.voice_minutes > 0 OR u.sms_count > 0 OR u.roaming_data_gb > 0)
) la ON true;
COMMENT ON VIEW kpi.v_customer_activity IS 'Dernier mois de consommation de chaque client et nombre de jours écoulés depuis.';
COMMENT ON COLUMN kpi.v_customer_activity.days_since_activity IS 'Jours entre la fin du dernier mois consommé et la date de référence.';

-- Factures : état de paiement selon la tolérance et la date de référence
CREATE VIEW kpi.v_invoices AS
SELECT i.invoice_id, i.customer_id, i.billing_month, i.issue_date, i.due_date,
       i.amount_usd,
       round(i.amount_usd / (1 + r.revenue_tax_rate_pct / 100), 2)              AS net_amount_usd,
       p.payment_date,
       coalesce(p.amount_usd, 0)                                                 AS paid_amount_usd,
       CASE WHEN p.payment_date IS NOT NULL THEN greatest(p.payment_date - i.due_date, 0) END AS days_late,
       CASE WHEN p.payment_date IS NULL AND i.due_date < r.reference_date THEN 'unpaid'
            WHEN p.payment_date IS NULL THEN 'not_due'
            WHEN p.payment_date > i.due_date + r.late_grace_days THEN 'paid_late'
            ELSE 'paid_on_time' END                                              AS payment_state,
       (p.payment_date IS NOT NULL AND p.payment_date > i.due_date + r.late_grace_days) AS is_late,
       (p.payment_date IS NULL AND i.due_date < r.reference_date)                AS is_unpaid
FROM billing.invoices i
CROSS JOIN rules.v_current r
LEFT JOIN billing.payments p ON p.invoice_id = i.invoice_id AND p.payment_date <= r.reference_date
WHERE i.billing_month <= r.reference_date;
COMMENT ON VIEW kpi.v_invoices IS 'Factures avec leur état de paiement (à temps, en retard, impayée, non échue) selon les règles.';
COMMENT ON COLUMN kpi.v_invoices.net_amount_usd IS 'Montant hors taxes selon revenue.tax_rate_pct.';
COMMENT ON COLUMN kpi.v_invoices.days_late IS 'Jours de retard après l''échéance (0 si payée à temps, NULL si non payée).';
COMMENT ON COLUMN kpi.v_invoices.is_late IS 'Payée après l''échéance augmentée de billing.late_grace_days.';
COMMENT ON COLUMN kpi.v_invoices.is_unpaid IS 'Non payée alors que l''échéance est passée.';

-- Clients perdus : résiliation, puis churn silencieux et involontaire si les règles les activent
CREATE VIEW kpi.v_lost_customers AS
WITH r AS (SELECT * FROM rules.v_current),
contract_loss AS (
    SELECT c.customer_id, c.churn_date AS lost_date, 'contract_termination'::text AS loss_type
    FROM crm.customers c CROSS JOIN r
    WHERE c.churn_date IS NOT NULL AND c.churn_date <= r.reference_date
),
silent_loss AS (
    SELECT a.customer_id,
           (a.last_activity_month + interval '1 month')::date - 1 + r.churn_silent_after_days AS lost_date,
           'silent'::text AS loss_type
    FROM kpi.v_customer_activity a CROSS JOIN r
    WHERE r.churn_include_silent AND a.days_since_activity >= r.churn_silent_after_days
),
unpaid AS (
    SELECT customer_id, due_date,
           (extract(year FROM billing_month) * 12 + extract(month FROM billing_month))::int
             - row_number() OVER (PARTITION BY customer_id ORDER BY billing_month)::int AS run_id
    FROM kpi.v_invoices
    WHERE is_unpaid
),
involuntary_loss AS (
    SELECT u.customer_id, min(u.due_date) AS lost_date, 'involuntary'::text AS loss_type
    FROM (SELECT customer_id, due_date,
                 row_number() OVER (PARTITION BY customer_id, run_id ORDER BY due_date) AS rank_in_run
          FROM unpaid) u
    CROSS JOIN r
    WHERE r.churn_include_involuntary AND u.rank_in_run = r.churn_involuntary_unpaid_invoices
    GROUP BY u.customer_id
)
SELECT DISTINCT ON (customer_id) customer_id, lost_date, loss_type
FROM (SELECT * FROM contract_loss UNION ALL SELECT * FROM silent_loss UNION ALL SELECT * FROM involuntary_loss) l
ORDER BY customer_id, lost_date, loss_type;
COMMENT ON VIEW kpi.v_lost_customers IS 'Clients perdus et date de perte, selon les règles churn.* (une ligne par client perdu).';
COMMENT ON COLUMN kpi.v_lost_customers.loss_type IS 'contract_termination (résiliation), silent (inactivité prolongée) ou involuntary (impayés).';

-- Vue client de référence : état, segments et données descriptives
CREATE VIEW kpi.v_customers AS
SELECT c.customer_id, c.gender, c.senior_citizen, c.has_partner, c.has_dependents, c.region_id,
       c.signup_date, c.tenure_months, ct.monthly_charges,
       a.last_activity_month, a.days_since_activity,
       l.lost_date, l.loss_type,
       CASE WHEN l.customer_id IS NOT NULL THEN 'lost'
            WHEN a.days_since_activity IS NULL OR a.days_since_activity >= r.dormancy_days THEN 'dormant'
            ELSE 'active' END                                                     AS customer_state,
       (l.customer_id IS NOT NULL)                                                AS is_lost,
       (l.customer_id IS NULL AND coalesce(a.days_since_activity >= r.dormancy_days, true)) AS is_dormant,
       (l.customer_id IS NULL AND (r.dormant_counts_as_active
                                   OR coalesce(a.days_since_activity < r.dormancy_days, false))) AS is_active,
       CASE WHEN c.tenure_months < r.tenure_new_max_months THEN 'new'
            WHEN c.tenure_months > r.tenure_loyal_min_months THEN 'loyal'
            ELSE 'established' END                                                AS tenure_band,
       CASE WHEN ct.monthly_charges < r.value_low_max_usd THEN 'low'
            WHEN ct.monthly_charges > r.value_high_min_usd THEN 'high'
            ELSE 'medium' END                                                     AS value_segment
FROM crm.customers c
CROSS JOIN rules.v_current r
JOIN crm.contracts ct ON ct.customer_id = c.customer_id
JOIN kpi.v_customer_activity a ON a.customer_id = c.customer_id
LEFT JOIN kpi.v_lost_customers l ON l.customer_id = c.customer_id
WHERE c.signup_date <= r.reference_date;
COMMENT ON VIEW kpi.v_customers IS
    'Un client par ligne avec son état selon les règles : utiliser is_active, is_lost, is_dormant au lieu de crm.customers.status.';
COMMENT ON COLUMN kpi.v_customers.customer_state IS 'active, dormant ou lost (selon customers.* et churn.*).';
COMMENT ON COLUMN kpi.v_customers.is_active IS 'Client actif selon les règles (dormants inclus si customers.dormant_counts_as_active).';
COMMENT ON COLUMN kpi.v_customers.is_lost IS 'Client perdu selon les règles churn.* ; la date est lost_date.';
COMMENT ON COLUMN kpi.v_customers.is_dormant IS 'Client non perdu sans consommation depuis customers.dormancy_days jours.';
COMMENT ON COLUMN kpi.v_customers.tenure_band IS 'new, established ou loyal selon les seuils segmentation.tenure_*.';
COMMENT ON COLUMN kpi.v_customers.value_segment IS 'low, medium ou high selon les seuils segmentation.value_*.';

-- Base du taux de churn, année par année
CREATE VIEW kpi.v_churn_base AS
SELECT y.period_year, c.customer_id, c.region_id,
       coalesce(c.lost_date BETWEEN make_date(y.period_year, 1, 1) AND make_date(y.period_year, 12, 31), false) AS is_lost_in_period
FROM kpi.v_customers c
CROSS JOIN rules.v_current r
CROSS JOIN LATERAL generate_series(
    (SELECT extract(year FROM min(signup_date))::int FROM crm.customers),
    extract(year FROM r.reference_date)::int) AS y(period_year)
WHERE c.signup_date <= make_date(y.period_year, 12, 31)
  AND (c.lost_date IS NULL OR c.lost_date >= make_date(y.period_year, 1, 1))
  AND (r.churn_rate_base = 'present_during_period' OR c.signup_date < make_date(y.period_year, 1, 1));
COMMENT ON VIEW kpi.v_churn_base IS
    'Clients composant la base du taux de churn de chaque année (règle churn.rate_base) ; taux = moyenne de is_lost_in_period.';

CREATE VIEW kpi.v_churn_rate_yearly AS
SELECT period_year,
       count(*)                                         AS base_customers,
       count(*) FILTER (WHERE is_lost_in_period)        AS lost_customers,
       round(100.0 * count(*) FILTER (WHERE is_lost_in_period) / count(*), 2) AS churn_rate_pct
FROM kpi.v_churn_base
GROUP BY period_year;
COMMENT ON VIEW kpi.v_churn_rate_yearly IS 'Taux de churn annuel de toute la base, selon les règles.';

-- Chiffre d'affaires par client et par mois
CREATE VIEW kpi.v_customer_monthly_revenue AS
SELECT i.customer_id, i.billing_month AS revenue_month,
       CASE WHEN r.revenue_basis = 'invoiced' THEN i.net_amount_usd
            ELSE round(i.paid_amount_usd / (1 + r.revenue_tax_rate_pct / 100), 2) END AS revenue_usd,
       (NOT r.arpu_exclude_inactive_months
        OR coalesce(u.data_gb > 0 OR u.voice_minutes > 0 OR u.sms_count > 0 OR u.roaming_data_gb > 0, false)) AS arpu_eligible
FROM kpi.v_invoices i
CROSS JOIN rules.v_current r
LEFT JOIN usage.monthly_usage u ON u.customer_id = i.customer_id AND u.usage_month = i.billing_month;
COMMENT ON VIEW kpi.v_customer_monthly_revenue IS
    'Chiffre d''affaires hors taxes par client et par mois (revenue.*). ARPU = sum(revenue_usd) / count(*) FILTER (WHERE arpu_eligible).';
COMMENT ON COLUMN kpi.v_customer_monthly_revenue.arpu_eligible IS 'Le client-mois compte au dénominateur de l''ARPU.';

CREATE VIEW kpi.v_monthly_arpu AS
SELECT revenue_month,
       sum(revenue_usd)                                AS revenue_usd,
       count(*) FILTER (WHERE arpu_eligible)           AS arpu_customers,
       round(sum(revenue_usd) / nullif(count(*) FILTER (WHERE arpu_eligible), 0), 2) AS arpu_usd
FROM kpi.v_customer_monthly_revenue
GROUP BY revenue_month;
COMMENT ON VIEW kpi.v_monthly_arpu IS 'Chiffre d''affaires et ARPU de chaque mois, selon les règles.';

-- Tickets : délai, SLA et satisfaction
CREATE VIEW kpi.v_tickets AS
SELECT t.ticket_id, t.customer_id, t.opened_at, t.closed_at, t.category, t.channel, t.priority, t.satisfaction_score,
       round((extract(epoch FROM t.closed_at - t.opened_at) / 3600)::numeric, 2) AS resolution_hours,
       s.sla_hours,
       CASE WHEN t.closed_at IS NOT NULL THEN extract(epoch FROM t.closed_at - t.opened_at) / 3600 <= s.sla_hours
            WHEN extract(epoch FROM (r.reference_date + 1)::timestamp - t.opened_at) / 3600 > s.sla_hours THEN false
       END AS within_sla,
       CASE WHEN t.satisfaction_score IS NOT NULL THEN t.satisfaction_score >= r.csat_min_score END AS is_satisfied
FROM support.tickets t
CROSS JOIN rules.v_current r
CROSS JOIN LATERAL (SELECT CASE t.priority WHEN 'high' THEN r.sla_high_hours
                                           WHEN 'medium' THEN r.sla_medium_hours
                                           ELSE r.sla_low_hours END AS sla_hours) s
WHERE t.opened_at < (r.reference_date + 1)::timestamp;
COMMENT ON VIEW kpi.v_tickets IS 'Tickets avec délai de résolution, respect du SLA (support.sla_*) et satisfaction (support.csat_min_score).';
COMMENT ON COLUMN kpi.v_tickets.within_sla IS 'true : résolu dans le SLA ; false : SLA dépassé (résolu ou non) ; NULL : ouvert et encore dans le délai.';
COMMENT ON COLUMN kpi.v_tickets.is_satisfied IS 'Note au moins égale à support.csat_min_score (NULL si non noté).';

-- Incidents : durée et incident long
CREATE VIEW kpi.v_incidents AS
SELECT inc.incident_id, inc.site_id, si.region_id, si.technology, inc.started_at, inc.resolved_at,
       inc.severity, inc.cause, inc.customers_impacted,
       round((extract(epoch FROM coalesce(inc.resolved_at, (r.reference_date + 1)::timestamp) - inc.started_at) / 3600)::numeric, 2) AS duration_hours,
       extract(epoch FROM coalesce(inc.resolved_at, (r.reference_date + 1)::timestamp) - inc.started_at) / 3600 >= r.long_incident_hours AS is_long
FROM network.incidents inc
JOIN network.sites si ON si.site_id = inc.site_id
CROSS JOIN rules.v_current r
WHERE inc.started_at < (r.reference_date + 1)::timestamp;
COMMENT ON VIEW kpi.v_incidents IS 'Incidents avec durée (jusqu''à la date de référence s''ils sont en cours) et indicateur d''incident long.';
COMMENT ON COLUMN kpi.v_incidents.is_long IS 'Durée au moins égale à network.long_incident_hours.';
