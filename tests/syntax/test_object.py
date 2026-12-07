"""Base :class:`Object` behaviour: type dispatch, serialization, lifecycle."""
import pytest

from vanillapdf import (
    ArrayObject,
    BooleanObject,
    Document,
    File,
    HexadecimalStringObject,
    IntegerObject,
    LiteralStringObject,
    NameObject,
    NullObject,
    Object,
    ObjectType,
    PdfError,
    RealObject,
    _vanillapdf,
)


def test_type_name():
    assert Object.type_name(ObjectType.NULL) == "Null"


def test_wrap_dispatches_to_subclass():
    # An object created as Integer, when re-wrapped from its handle, comes back
    # as an IntegerObject.
    obj = IntegerObject.create(5)
    wrapped = Object._wrap(obj._handle)
    obj._handle = None  # detach so we don't double-release the shared handle
    with wrapped:
        assert isinstance(wrapped, IntegerObject)
        assert wrapped.value == 5


def test_wrap_string_dispatches_to_hex():
    obj = HexadecimalStringObject.create("Hi")
    wrapped = Object._wrap(obj._handle)
    obj._handle = None
    with wrapped:
        assert isinstance(wrapped, HexadecimalStringObject)


@pytest.mark.parametrize("factory, expected_cls", [
    (lambda: NullObject.create(), NullObject),
    (lambda: BooleanObject.create(True), BooleanObject),
    (lambda: IntegerObject.create(1), IntegerObject),
    (lambda: RealObject.create(1.0, 2), RealObject),
    (lambda: NameObject.create("X"), NameObject),
    (lambda: LiteralStringObject.create("x"), LiteralStringObject),
    (lambda: HexadecimalStringObject.create("x"), HexadecimalStringObject),
    (lambda: ArrayObject.create(), ArrayObject),
])
def test_wrap_dispatch_all(factory, expected_cls):
    obj = factory()
    wrapped = Object._wrap(obj._handle)
    obj._handle = None  # transfer ownership of the shared handle to `wrapped`
    with wrapped:
        assert isinstance(wrapped, expected_cls)


def test_to_pdf():
    with IntegerObject.create(7) as obj:
        assert obj.to_pdf() == b"7"


def test_offset_is_int():
    # A freshly constructed object is not tied to a file offset.
    with IntegerObject.create(7) as obj:
        assert isinstance(obj.offset, int)


def test_repr():
    obj = IntegerObject.create(7)
    assert "IntegerObject" in repr(obj)
    obj.close()
    assert "closed" in repr(obj)


def test_use_after_close_raises():
    obj = IntegerObject.create(1)
    obj.close()
    with pytest.raises(ValueError):
        _ = obj.value


def test_wrong_type_accessor_raises_pdf_error():
    """Reading an Integer value from a Boolean object must fail in the library
    (IntegerObject_FromObject) and surface as PdfError, not garbage."""
    with BooleanObject.create(True) as boolean:
        with pytest.raises(PdfError) as exc:
            _vanillapdf.integer_object_get_value(boolean._handle)
        assert isinstance(exc.value.error_code, int)


def test_direct_object_is_not_indirect():
    """An object built in memory has no cross-reference entry, so it has no
    object or generation number."""
    with IntegerObject.create(7) as obj:
        assert obj.is_indirect is False
        assert obj.object_number is None
        assert obj.generation_number is None


def test_indirect_object_numbers(plain_pdf):
    """An object loaded through the cross-reference table reports the numbers
    it was looked up by."""
    with File.open(plain_pdf) as file:
        file.initialize()
        with file.get_indirect_object(1, 0) as obj:
            assert obj.is_indirect is True
            assert obj.object_number == 1
            assert obj.generation_number == 0


def test_page_base_object_is_indirect(plain_pdf):
    """Page dictionaries are always indirect; the page's numbers resolve back
    to the same object through the file."""
    with Document.open(plain_pdf) as doc:
        page = doc.get_catalog().get_pages()[0]
        with page, page.base_object as base:
            assert base.is_indirect is True
            assert base.object_number is not None
            assert base.object_number > 0
            assert base.generation_number == 0
