# Environment Configuration Examples

This directory contains example templates for Google API configuration files. The actual configuration files should be placed in `app/env/` directory (which is ignored by git for security).

## Required Files

### `confidential.json`
Google OAuth2 client credentials for Gmail API access.

**Setup:**
1. Go to [Google Cloud Console](https://console.cloud.google.com/)
2. Create a new project or select existing project
3. Enable Gmail API
4. Create OAuth2 credentials (Desktop Application)
5. Download the credentials file and rename to `confidential.json`
6. Create `app/env/` directory if it doesn't exist
7. Place the file in `app/env/confidential.json`

**Example:** See `confidential.json.example` in this directory

### `token.json`
OAuth2 access and refresh tokens for authenticated Gmail access.

**Setup:**
- This file is automatically created when you first authenticate
- Run the Gmail authentication script: `python scripts/setup_gmail_auth.py`
- Follow the browser authentication flow
- The token file will be created automatically in `app/env/token.json`

**Example:** See `token.json.example` in this directory

### `state.json`
Google Drive webhook state and channel information.

**Setup:**
- This file is automatically created when webhooks are registered
- Contains webhook channel ID and expiration information
- Managed automatically by the webhook system in `app/env/state.json`

**Example:** See `state.json.example` in this directory

## Security Notes

- The actual configuration files in `app/env/` are ignored by git (.gitignore)
- Never commit actual credential files to version control
- Keep credential files secure and restrict access
- Rotate tokens periodically for security
- This examples directory is visible on GitHub for reference only

## File Permissions

Recommended file permissions for production:
```bash
# Create the env directory first
mkdir -p app/env

# Set secure permissions
chmod 700 app/env/          # Directory access for owner only
chmod 600 app/env/*.json    # Files read/write for owner only
```

## Troubleshooting

### Token Expired
If you get authentication errors:
1. Delete `app/env/token.json`
2. Run `python scripts/setup_gmail_auth.py`
3. Complete the authentication flow again

### Invalid Credentials
If you get credential errors:
1. Verify `app/env/confidential.json` format matches the example in this directory
2. Ensure the Google Cloud project has Gmail API enabled
3. Check that OAuth2 credentials are for "Desktop Application" type

### Webhook Issues
If webhooks stop working:
1. Check `app/env/state.json` for expiration timestamp
2. Run `python dev-tools/renew_webhook.py` to manually renew
3. Verify webhook URL is accessible from Google servers
