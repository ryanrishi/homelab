# Generate a random secret for the tunnel
resource "random_id" "tunnel_secret" {
  byte_length = 32
}

# Create the Cloudflare Tunnel
resource "cloudflare_zero_trust_tunnel_cloudflared" "homeassistant" {
  account_id    = var.cloudflare_account_id
  name          = var.tunnel_name
  tunnel_secret = random_id.tunnel_secret.b64_std
}

# Configure the tunnel to route traffic to Home Assistant
resource "cloudflare_zero_trust_tunnel_cloudflared_config" "homeassistant" {
  account_id = var.cloudflare_account_id
  tunnel_id  = cloudflare_zero_trust_tunnel_cloudflared.homeassistant.id

  config = {
    ingress = [
      {
        hostname = "${var.subdomain}.${var.domain}"
        service  = var.homeassistant_url
      },
      {
        service = "http_status:404"
      },
    ]
  }
}

# Create DNS record pointing to the tunnel
resource "cloudflare_dns_record" "homeassistant" {
  zone_id = var.cloudflare_zone_id
  name    = "${var.subdomain}.${var.domain}"
  content = "${cloudflare_zero_trust_tunnel_cloudflared.homeassistant.id}.cfargotunnel.com"
  type    = "CNAME"
  proxied = true
  ttl     = 1
  comment = "Cloudflare Tunnel for Home Assistant"
}

data "cloudflare_zero_trust_tunnel_cloudflared_token" "homeassistant" {
  account_id = var.cloudflare_account_id
  tunnel_id  = cloudflare_zero_trust_tunnel_cloudflared.homeassistant.id
}
