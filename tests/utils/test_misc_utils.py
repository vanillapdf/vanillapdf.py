import pytest

import vanillapdf


def test_initialize_openssl_is_deprecated():
    """Initializing OpenSSL still works but warns: the library initializes it
    on first use.

    Note: we intentionally do not call cleanup_openssl() here, since tearing
    down the crypto backend can affect other tests (e.g. encrypted document
    handling) depending on execution order.
    """
    with pytest.deprecated_call():
        assert vanillapdf.MiscUtils.initialize_openssl() is None
