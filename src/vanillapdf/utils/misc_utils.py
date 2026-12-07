import warnings

from .. import _vanillapdf


class MiscUtils:
    """Miscellaneous library-level utilities.

    .. deprecated::
        Both methods wrap native functions that Vanilla.PDF deprecates in favour
        of ``CryptoUtils``. The library initializes OpenSSL on first use, so
        neither call is needed.
    """

    @staticmethod
    def initialize_openssl() -> None:
        """Initialize the OpenSSL backend used for cryptographic operations.

        .. deprecated:: Not needed; the library initializes OpenSSL on first use.
        """
        warnings.warn(
            "MiscUtils.initialize_openssl() is deprecated and not needed: the "
            "library initializes OpenSSL on first use.",
            DeprecationWarning, stacklevel=2)
        _vanillapdf.misc_utils_initialize_openssl()

    @staticmethod
    def cleanup_openssl() -> None:
        """Tear down the OpenSSL backend previously initialized.

        .. deprecated:: Not needed; the library cleans up OpenSSL at exit.
        """
        warnings.warn(
            "MiscUtils.cleanup_openssl() is deprecated and not needed: the "
            "library cleans up OpenSSL at exit.",
            DeprecationWarning, stacklevel=2)
        _vanillapdf.misc_utils_cleanup_openssl()
