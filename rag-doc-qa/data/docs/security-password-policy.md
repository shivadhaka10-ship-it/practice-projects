# Meridian — Password and Account Security

Passwords must be at least **10 characters** long and include an uppercase letter, a lowercase letter, and a number. A special character is recommended but not required. New and changed passwords are checked against a list of known-breached passwords and rejected if they match.

**Multi-factor authentication (MFA)** supports time-based one-time passwords (TOTP) from authenticator apps and hardware security keys (WebAuthn / FIDO2). SMS codes are **not** supported. Business and Enterprise admins can require MFA for all members.

Sessions expire after 14 days of inactivity, and no session lasts longer than 90 days regardless of activity. After 5 failed login attempts an account is locked for 15 minutes.
