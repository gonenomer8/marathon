"""
One-time setup for sign-up from the phone.

Creates an RSA key pair. The private key becomes the GitHub secret
SIGNUP_PRIVATE_KEY (only GitHub Actions can read it); the public key is saved
to signup_pubkey.pem and goes into the website, so a phone can encrypt the
Garmin login before it leaves the phone.

Needs: GH_TOKEN = a token that may write repository secrets (ADMIN_TOKEN).
"""
import os
import subprocess
import sys
from pathlib import Path

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa

HERE = Path(__file__).resolve().parent
pub_file = HERE / "signup_pubkey.pem"
if pub_file.exists() and os.environ.get("FORCE") != "yes":
    sys.exit("signup_pubkey.pem already exists - run with force to make new keys")

key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
private_pem = key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                                serialization.NoEncryption()).decode()
public_pem = key.public_key().public_bytes(serialization.Encoding.PEM,
                                           serialization.PublicFormat.SubjectPublicKeyInfo).decode()

subprocess.run(["gh", "secret", "set", "SIGNUP_PRIVATE_KEY"], input=private_pem, text=True, check=True)
pub_file.write_text(public_pem, encoding="utf-8")
print("Sign-up keys created: private key saved as a secret, public key in signup_pubkey.pem")
