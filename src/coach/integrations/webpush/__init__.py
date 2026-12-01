"""Web Push (v2-4): phone notifications for the installed app, by the published standards.

- RFC 8292 (VAPID): each request is signed with the app's own P-256 key (`py-vapid`). The
  private key lives in the keyring locally and in Secret Manager in the cloud
  (`secrets.PUSH_VAPID_KEY`); the public key is what the phone subscribes with.
- RFC 8291 (message encryption, aes128gcm): the text is encrypted for that one phone
  (`http-ece`), so the push service (Google's, on Android) only carries ciphertext.

Subscriptions come from the phone and are untrusted: only HTTPS endpoints of known push
services are ever contacted, and endpoints are never logged.
"""
