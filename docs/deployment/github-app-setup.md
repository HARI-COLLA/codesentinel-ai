# GitHub App Setup Guide

## Overview

CodeSentinel AI integrates with GitHub using a GitHub App. This guide walks you through creating and configuring the GitHub App for development and production.

## Step 1: Create a GitHub App

### Development (Local)
1. Go to **GitHub Settings** → **Developer Settings** → **GitHub Apps**
2. Click **New GitHub App**
3. Fill in the following details:

**Basic Information:**
- GitHub App name: `CodeSentinel AI (Development)`
- Homepage URL: `http://localhost:3000`
- Callback URL: `http://localhost:3000/auth/github/callback`

**Webhook Configuration:**
- Webhook URL: `http://localhost:8000/api/v1/webhooks/github`
- Webhook secret: Generate a random string (e.g., `dev-webhook-secret-2026`)
- Check **Active** for webhook

**Permissions:**

| Permission | Access Level | Reason |
|------------|--------------|--------|
| Repository contents | Read-only | Read code for analysis |
| Pull requests | Read & write | Read PR details, post comments |
| Commit statuses | Read-only | Check commit status |
| Metadata | Read-only | Basic repository info |

**Subscribe to events:**
- [x] Pull request
- [x] Installation
- [x] Installation repositories

**Where can this GitHub App be installed?**
- [x] Only on this account (for development)
- [ ] Any account

4. Click **Create GitHub App**

### Production
For production, create a separate GitHub App with:

**Basic Information:**
- GitHub App name: `CodeSentinel AI`
- Homepage URL: `https://your-domain.com`
- Callback URL: `https://your-domain.com/auth/github/callback`

**Webhook Configuration:**
- Webhook URL: `https://your-api-domain.com/api/v1/webhooks/github`
- Webhook secret: Generate a secure random string

**Permissions:** Same as development
**Events:** Same as development
**Installation:** Any account

## Step 2: Generate Private Key

1. On your GitHub App page, scroll to **Private keys**
2. Click **Generate a private key**
3. Download the `.pem` file
4. Save it securely (never commit to version control)

## Step 3: Configure Environment Variables

Update your `.env` file with the GitHub App credentials:

```bash
# GitHub App Configuration
GITHUB_APP_ID="your_app_id"
GITHUB_APP_PRIVATE_KEY="-----BEGIN RSA PRIVATE KEY-----\n...\n-----END RSA PRIVATE KEY-----"
GITHUB_WEBHOOK_SECRET="your_webhook_secret"
```

**Important:**
- Replace newlines in the private key with `\n`
- The private key should be a single line with `\n` characters

## Step 4: Install the GitHub App

### Development Installation
1. Go to your GitHub App settings
2. Click **Install App**
3. Select your account or organization
4. Choose repositories (select all or specific ones)
5. Click **Install**

### Installation Flow for Users
When users connect repositories through the CodeSentinel dashboard:

1. User clicks "Connect Repository"
2. App redirects to GitHub App installation URL
3. User selects organization/repositories
4. GitHub redirects back with installation ID
5. CodeSentinel stores installation ID and connects repositories

## Step 5: Webhook Configuration

### Local Development with ngrok
For local development, use ngrok to expose your local server:

```bash
# Install ngrok
# On Windows: choco install ngrok
# On Mac: brew install ngrok

# Start ngrok
ngrok http 8000

# Update webhook URL in GitHub App
# Use: https://your-ngrok-url.ngrok.io/api/v1/webhooks/github
```

### Production Webhooks
For production, ensure:
- SSL/TLS is enabled (HTTPS)
- Webhook URL is publicly accessible
- Rate limiting is configured
- Webhook secret is properly validated

## Step 6: Testing the Integration

### 1. Test Webhook Delivery
1. Go to GitHub App → **Advanced** → **Recent Deliveries**
2. Select a delivery and click **Redeliver**
3. Check your server logs for the webhook

### 2. Test API Access
```python
# Example test script
import asyncio
from app.services.github_service import GitHubService

async def test_github_api():
    # Initialize service
    service = GitHubService(None)
    
    # Test JWT token generation
    try:
        token = service.create_jwt_token()
        print(f"✅ JWT token generated: {token[:50]}...")
    except Exception as e:
        print(f"❌ Failed to generate JWT: {e}")
    
    # Test installation token (requires actual installation)
    # token = await service.get_installation_access_token("installation_id")

asyncio.run(test_github_api())
```

### 3. Test Pull Request Flow
1. Create a test repository
2. Install the GitHub App on it
3. Create a pull request
4. Check if webhook is received
5. Verify review job is created

## Step 7: Security Considerations

### Private Key Security
- **Never commit** private key to version control
- Use environment variables or secret management
- Rotate keys periodically
- Store keys securely (AWS Secrets Manager, HashiCorp Vault, etc.)

### Webhook Security
- Always validate webhook signatures
- Use strong webhook secrets
- Implement rate limiting
- Log webhook deliveries

### API Rate Limits
GitHub API has rate limits:
- 5000 requests per hour for authenticated requests
- Use installation tokens (higher limits)
- Implement caching where possible
- Handle rate limit errors gracefully

## Step 8: Troubleshooting

### Common Issues

**1. Webhook Signature Validation Fails**
- Check webhook secret matches
- Ensure payload is raw bytes, not decoded JSON
- Verify timestamp is within tolerance

**2. JWT Token Generation Fails**
- Check private key format (newlines as `\n`)
- Verify App ID is correct
- Ensure key is not expired

**3. Installation Token Fails**
- Verify installation ID is correct
- Check App has necessary permissions
- Ensure installation is not suspended

**4. Webhook Not Received**
- Check ngrok/URL is accessible
- Verify GitHub App webhook is active
- Check server logs for errors

### Debug Logs
Enable debug logging in your `.env`:

```bash
DEBUG=true
```

Check logs for:
- Webhook receipt and validation
- JWT token generation
- API request/response
- Error messages

## Step 9: Production Deployment

### Environment Variables
Set these in your production environment:

```bash
# Production GitHub App
GITHUB_APP_ID="prod_app_id"
GITHUB_APP_PRIVATE_KEY="-----BEGIN RSA PRIVATE KEY-----\n...\n-----END RSA PRIVATE KEY-----"
GITHUB_WEBHOOK_SECRET="prod_webhook_secret"

# Security
SECRET_KEY="strong-secret-key-for-jwt"
```

### Monitoring
- Monitor webhook delivery success rate
- Track API rate limit usage
- Log installation events
- Alert on authentication failures

### Scaling Considerations
- Multiple workers for parallel review processing
- Database connection pooling
- Redis for caching and queue
- Load balancing for webhooks

## Step 10: Maintenance

### Regular Tasks
1. **Rotate keys:** Private keys every 6-12 months
2. **Update permissions:** As new features are added
3. **Monitor usage:** API rate limits, webhook volume
4. **Review logs:** Security events, errors

### Backup
- Backup GitHub App configuration
- Store private keys securely
- Keep webhook secrets backed up

## Additional Resources

- [GitHub App Documentation](https://docs.github.com/en/apps)
- [Webhook Events](https://docs.github.com/en/webhooks-and-events/webhooks/webhook-events-and-payloads)
- [Rate Limits](https://docs.github.com/en/rest/using-the-rest-api/rate-limits-for-the-rest-api)
- [JWT for GitHub Apps](https://docs.github.com/en/apps/creating-github-apps/authenticating-with-a-github-app/generating-a-json-web-token-jwt-for-a-github-app)

## Support

For issues with GitHub integration:
1. Check the troubleshooting section
2. Review server logs
3. Test with ngrok for local development
4. Contact support if issues persist

---

*This guide covers the complete GitHub App setup process. Follow each step carefully for a successful integration.*