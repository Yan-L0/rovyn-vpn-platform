-- Only project fields needed by the admin table. No subscription URLs or keys.
WITH access AS (
    SELECT subscription_id, provider_user_id, provider_username AS username,
           'Подписка' AS label FROM vpn_accounts WHERE provider = 'remnawave'
    UNION ALL
    SELECT subscription_id, provider_user_id, 'dev_' || replace(id::text, '-', ''),
           'Устройство · ' || name FROM vpn_devices WHERE provider_user_id IS NOT NULL
), owners AS (
    SELECT u.id, u.display_name,
           ARRAY(SELECT telegram_id::text FROM telegram_accounts WHERE user_id = u.id ORDER BY telegram_id) AS telegram,
           ARRAY(SELECT email FROM email_accounts WHERE user_id = u.id ORDER BY email) AS email
    FROM users u
)
SELECT coalesce(json_object_agg(a.provider_user_id, json_build_object(
    'username', a.username, 'access', a.label, 'name', o.display_name,
    'telegram', o.telegram, 'email', o.email)), '{}'::json)
FROM access a JOIN subscriptions s ON s.id = a.subscription_id JOIN owners o ON o.id = s.user_id;
