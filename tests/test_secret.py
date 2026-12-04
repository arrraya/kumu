"""
Kumü — a deployment without JWT_SECRET refuses to start
=======================================================

    python3 tests/test_secret.py

`SECRET_KEY` fell back to "insecure-development-secret-change-me" when
JWT_SECRET was unset. arrraya/kumu is a public repository, so that string
is readable by anybody: a deployment running on the fallback lets a
stranger sign a token for any organisation and write to it. Every tenancy
guard in the codebase sits behind this one value.

The comment above it claimed the fallback was "deliberately obvious in
logs if it ever reaches production", and nothing logged anything - the
single safeguard it described did not exist.

The guard is deliberately narrow, because a blunt one is its own outage:

  - JWT_SECRET set            -> nothing changes, anywhere.
  - unset, looks deployed     -> refuses to start.
  - unset, local checkout     -> starts, and says so every time.

"Looks deployed" reads RAILWAY_ENVIRONMENT, RAILWAY_PROJECT_ID (Railway
sets both itself) or ENV/ENVIRONMENT naming production.

WHY THIS READS THE SOURCE
-------------------------
Importing `app.core.security` pulls in python-jose, which is not in every
environment these tests run in, and the guard runs at import time so it
cannot be exercised by calling a function afterwards. So the block is
read out of the file and executed on its own, the same move
`tests/test_adaptation.py` makes for the endpoint it checks. It means
this file can drift from the module if the block is renamed, which the
first test checks for.
"""
import io
import logging
import os
import unittest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RUTA = os.path.join(REPO, "backend", "app", "core", "security.py")

INICIO = "_SECRETO_DEV = "
FIN = "# auto_error=False"

LIMPIAR = ("JWT_SECRET", "RAILWAY_ENVIRONMENT", "RAILWAY_PROJECT_ID",
           "ENV", "ENVIRONMENT")


def bloque():
    texto = io.open(RUTA, encoding="utf-8").read()
    return texto[texto.index(INICIO):texto.index(FIN)]


def correr(**entorno):
    """Execute the guard under a given environment. Returns the SECRET_KEY
    it settled on, or raises whatever the guard raises."""
    guardado = dict(os.environ)
    try:
        for clave in LIMPIAR:
            os.environ.pop(clave, None)
        os.environ.update(entorno)
        ns = {"os": os, "logging": logging}
        exec(bloque(), ns)
        return ns["SECRET_KEY"], ns["_SECRETO_DEV"]
    finally:
        os.environ.clear()
        os.environ.update(guardado)


class TheGuardIsWhereThisFileThinksItIs(unittest.TestCase):

    def test_the_block_is_still_in_the_module(self):
        """If the block was renamed, every test below would pass vacuously
        against nothing. index() raising is the point."""
        self.assertIn("JWT_SECRET", bloque())
        self.assertIn("RAILWAY_ENVIRONMENT", bloque())


class ADeploymentWithoutTheSecretRefusesToStart(unittest.TestCase):

    def test_railway_without_the_secret_refuses(self):
        with self.assertRaises(RuntimeError):
            correr(RAILWAY_ENVIRONMENT="production")

    def test_the_project_id_alone_is_enough_to_refuse(self):
        """Railway sets this whether or not the environment is named."""
        with self.assertRaises(RuntimeError):
            correr(RAILWAY_PROJECT_ID="abc123")

    def test_env_production_refuses(self):
        with self.assertRaises(RuntimeError):
            correr(ENV="production")

    def test_environment_production_refuses(self):
        with self.assertRaises(RuntimeError):
            correr(ENVIRONMENT="PRODUCTION")

    def test_the_refusal_says_what_to_do(self):
        with self.assertRaises(RuntimeError) as capturado:
            correr(ENV="prod")
        dicho = str(capturado.exception)
        self.assertIn("JWT_SECRET", dicho)
        self.assertIn("public repository", dicho)


class AConfiguredDeploymentIsUntouched(unittest.TestCase):

    def test_railway_with_the_secret_starts(self):
        clave, dev = correr(RAILWAY_ENVIRONMENT="production",
                            JWT_SECRET="x" * 40)
        self.assertEqual(clave, "x" * 40)
        self.assertNotEqual(clave, dev)

    def test_an_empty_secret_counts_as_unset(self):
        """`os.environ.get(...) or fallback`, not `get(..., fallback)`: a
        variable set to the empty string is a variable nobody set."""
        with self.assertRaises(RuntimeError):
            correr(RAILWAY_ENVIRONMENT="production", JWT_SECRET="")


class ALocalCheckoutStillRuns(unittest.TestCase):

    def test_it_starts_on_the_fallback(self):
        clave, dev = correr()
        self.assertEqual(clave, dev)

    def test_it_warns_every_time(self):
        with self.assertLogs(level="WARNING") as registro:
            correr()
        self.assertTrue(any("JWT_SECRET" in linea for linea in registro.output),
                        registro.output)


if __name__ == "__main__":
    unittest.main(verbosity=2)
