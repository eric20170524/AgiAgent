import base64
import os
import json
from pathlib import Path
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ed25519, x25519
from cryptography.hazmat.primitives.kdf.hkdf import HKDF
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from datetime import datetime, timedelta
from typing import Any, Union, Optional
from jose import jwt
import bcrypt

class SecurityManager:
    """Handles DID generation, signing, and End-to-End Encryption (E2EE)."""
    
    def __init__(self, keys_dir: Path):
        self.keys_dir = keys_dir
        self.keys_dir.mkdir(parents=True, exist_ok=True)
        self.priv_key_path = self.keys_dir / "id_ed25519"
        self.pub_key_path = self.keys_dir / "id_ed25519.pub"
        self.x25519_priv_key_path = self.keys_dir / "id_x25519"
        self.x25519_pub_key_path = self.keys_dir / "id_x25519.pub"
        
        self._private_key = None
        self._public_key = None
        self._x25519_private_key = None
        self._x25519_public_key = None
        
        self._load_or_generate_keys()

    def _load_or_generate_keys(self):
        # Ed25519 for signing
        if self.priv_key_path.exists():
            with open(self.priv_key_path, "rb") as f:
                self._private_key = ed25519.Ed25519PrivateKey.from_private_bytes(f.read())
        else:
            self._private_key = ed25519.Ed25519PrivateKey.generate()
            with open(self.priv_key_path, "wb") as f:
                f.write(self._private_key.private_bytes_raw())
        
        self._public_key = self._private_key.public_key()
        with open(self.pub_key_path, "wb") as f:
            f.write(self._public_key.public_bytes_raw())

        # X25519 for encryption
        if self.x25519_priv_key_path.exists():
            with open(self.x25519_priv_key_path, "rb") as f:
                self._x25519_private_key = x25519.X25519PrivateKey.from_private_bytes(f.read())
        else:
            self._x25519_private_key = x25519.X25519PrivateKey.generate()
            with open(self.x25519_priv_key_path, "wb") as f:
                f.write(self._x25519_private_key.private_bytes_raw())
                
        self._x25519_public_key = self._x25519_private_key.public_key()
        with open(self.x25519_pub_key_path, "wb") as f:
            f.write(self._x25519_public_key.public_bytes_raw())

    def get_public_key_b64(self) -> str:
        """Legacy access for DID/Signing"""
        return base64.b64encode(self._public_key.public_bytes_raw()).decode()
        
    def get_public_keys(self) -> dict:
        return {
            "sign": base64.b64encode(self._public_key.public_bytes_raw()).decode(),
            "enc": base64.b64encode(self._x25519_public_key.public_bytes_raw()).decode()
        }

    def sign(self, message: str) -> str:
        signature = self._private_key.sign(message.encode())
        return base64.b64encode(signature).decode()

    def verify(self, message: str, signature_b64: str, public_key_b64: str) -> bool:
        try:
            pub_bytes = base64.b64decode(public_key_b64)
            pub_key = ed25519.Ed25519PublicKey.from_public_bytes(pub_bytes)
            pub_key.verify(base64.b64decode(signature_b64), message.encode())
            return True
        except Exception:
            return False

    def encrypt_payload(self, payload: dict, recipient_enc_pub_key_b64: str) -> str:
        """E2EE using ECIES-like approach (X25519 + AES-GCM)."""
        ephemeral_priv = x25519.X25519PrivateKey.generate()
        recipient_pub_bytes = base64.b64decode(recipient_enc_pub_key_b64)
        recipient_x_pub = x25519.X25519PublicKey.from_public_bytes(recipient_pub_bytes)
        
        shared_key = ephemeral_priv.exchange(recipient_x_pub)
        
        derived_key = HKDF(
            algorithm=hashes.SHA256(),
            length=32,
            salt=None,
            info=b"nanomate-e2ee",
        ).derive(shared_key)
        
        aesgcm = AESGCM(derived_key)
        nonce = os.urandom(12)
        ciphertext = aesgcm.encrypt(nonce, json.dumps(payload).encode(), None)
        
        bundle = {
            "e_pub": base64.b64encode(ephemeral_priv.public_key().public_bytes_raw()).decode(),
            "nonce": base64.b64encode(nonce).decode(),
            "data": base64.b64encode(ciphertext).decode()
        }
        return base64.b64encode(json.dumps(bundle).encode()).decode()

    def decrypt_payload(self, encrypted_bundle_b64: str) -> dict:
        """Decrypt E2EE payload using our private key."""
        bundle_str = base64.b64decode(encrypted_bundle_b64).decode()
        bundle = json.loads(bundle_str)
        
        e_pub_bytes = base64.b64decode(bundle["e_pub"])
        nonce = base64.b64decode(bundle["nonce"])
        ciphertext = base64.b64decode(bundle["data"])
        
        ephemeral_pub = x25519.X25519PublicKey.from_public_bytes(e_pub_bytes)
        shared_key = self._x25519_private_key.exchange(ephemeral_pub)
        
        derived_key = HKDF(
            algorithm=hashes.SHA256(),
            length=32,
            salt=None,
            info=b"nanomate-e2ee",
        ).derive(shared_key)
        
        aesgcm = AESGCM(derived_key)
        plaintext = aesgcm.decrypt(nonce, ciphertext, None)
        return json.loads(plaintext.decode())

# JWT configuration
# In production, these should be in .env
SECRET_KEY = os.getenv("SECRET_KEY", "agentmate-secret-key-change-me-in-production")
ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_DAYS = 15

def create_access_token(
    subject: Union[str, Any], expires_delta: Optional[timedelta] = None
) -> str:
    if expires_delta:
        expire = datetime.utcnow() + expires_delta
    else:
        expire = datetime.utcnow() + timedelta(days=ACCESS_TOKEN_EXPIRE_DAYS)
    
    to_encode = {"exp": expire, "sub": str(subject)}
    encoded_jwt = jwt.encode(to_encode, SECRET_KEY, algorithm=ALGORITHM)
    return encoded_jwt

def verify_password(plain_password: str, hashed_password: str) -> bool:
    try:
        # Check if the hash matches. Encode both to bytes.
        return bcrypt.checkpw(plain_password.encode('utf-8'), hashed_password.encode('utf-8'))
    except Exception:
        return False

def get_password_hash(password: str) -> str:
    # Generate salt and hash the password. Decode back to string for db storage.
    return bcrypt.hashpw(password.encode('utf-8'), bcrypt.gensalt()).decode('utf-8')
