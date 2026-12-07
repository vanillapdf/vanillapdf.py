#define PY_SSIZE_T_CLEAN

#include <Python.h>

#include <vanillapdf/c_values.h>
#include <vanillapdf/utils/c_buffer.h>
#include <vanillapdf/syntax/c_object.h>
#include <vanillapdf/syntax/c_string_object.h>

#include "syntax/string_object.h"
#include "syntax/object.h"
#include "utils/buffer.h"
#include "common.h"

/* ---- String (base) ------------------------------------------------------ */

PyObject* string_object_get_string_type(PyObject* self, PyObject* args) {
    PyObject* capsule = nullptr;
    if (!PyArg_ParseTuple(args, "O", &capsule)) {
        return nullptr;
    }

    StringObjectHandle* string = object_cast<StringObjectHandle>(
        capsule, StringObject_FromObject, "StringObject_FromObject");
    if (string == nullptr) {
        return nullptr;
    }
    SCOPE_GUARD([string] { release_without_gil(StringObject_Release, string); });

    StringType type = StringType_Undefined;
    error_type err = without_gil([string, &type] {
        return StringObject_GetStringType(string, &type);
    });
    if (err != VANILLAPDF_ERROR_SUCCESS) {
        return raise_last_error(err, "StringObject_GetStringType");
    }

    return to_python(type);
}

PyObject* string_object_get_value(PyObject* self, PyObject* args) {
    PyObject* capsule = nullptr;
    if (!PyArg_ParseTuple(args, "O", &capsule)) {
        return nullptr;
    }

    StringObjectHandle* string = object_cast<StringObjectHandle>(
        capsule, StringObject_FromObject, "StringObject_FromObject");
    if (string == nullptr) {
        return nullptr;
    }
    SCOPE_GUARD([string] { release_without_gil(StringObject_Release, string); });

    BufferHandle* buffer = nullptr;
    error_type err = without_gil([string, &buffer] {
        return StringObject_GetValue(string, &buffer);
    });
    if (err != VANILLAPDF_ERROR_SUCCESS) {
        return raise_last_error(err, "StringObject_GetValue");
    }

    return buffer_capsule_from_handle(buffer);
}

PyObject* string_object_set_value(PyObject* self, PyObject* args) {
    PyObject* capsule = nullptr;
    PyObject* buffer_capsule = nullptr;
    if (!PyArg_ParseTuple(args, "OO", &capsule, &buffer_capsule)) {
        return nullptr;
    }

    auto buffer = capsule_cast<BufferHandle>(buffer_capsule, "VanillaPDF.Buffer");
    if (!buffer) {
        return nullptr;
    }

    StringObjectHandle* string = object_cast<StringObjectHandle>(
        capsule, StringObject_FromObject, "StringObject_FromObject");
    if (string == nullptr) {
        return nullptr;
    }
    SCOPE_GUARD([string] { release_without_gil(StringObject_Release, string); });

    error_type err = without_gil([string, buffer = buffer.get()] {
        return StringObject_SetValue(string, buffer);
    });
    if (err != VANILLAPDF_ERROR_SUCCESS) {
        return raise_last_error(err, "StringObject_SetValue");
    }

    Py_RETURN_NONE;
}

/* ---- Literal / Hexadecimal string constructors -------------------------- */

PyObject* literal_string_object_create_from_decoded_string(PyObject* self, PyObject* args) {
    const char* value = nullptr;
    if (!PyArg_ParseTuple(args, "s", &value)) {
        return nullptr;
    }

    LiteralStringObjectHandle* literal = nullptr;
    error_type create_err = without_gil([value, &literal] {
        return LiteralStringObject_CreateFromDecodedString(value, &literal);
    });
    if (create_err != VANILLAPDF_ERROR_SUCCESS) {
        return raise_last_error(create_err, "LiteralStringObject_CreateFromDecodedString");
    }
    SCOPE_GUARD([literal] { release_without_gil(LiteralStringObject_Release, literal); });

    StringObjectHandle* string = nullptr;
    error_type to_string_err = without_gil([literal, &string] {
        return LiteralStringObject_ToStringObject(literal, &string);
    });
    if (to_string_err != VANILLAPDF_ERROR_SUCCESS) {
        return raise_last_error(to_string_err, "LiteralStringObject_ToStringObject");
    }
    SCOPE_GUARD([string] { release_without_gil(StringObject_Release, string); });

    ObjectHandle* object = nullptr;
    error_type to_object_err = without_gil([string, &object] {
        return StringObject_ToObject(string, &object);
    });
    if (to_object_err != VANILLAPDF_ERROR_SUCCESS) {
        return raise_last_error(to_object_err, "StringObject_ToObject");
    }

    return object_capsule_from_handle(object);
}

PyObject* hexadecimal_string_object_create_from_decoded_string(PyObject* self, PyObject* args) {
    const char* value = nullptr;
    if (!PyArg_ParseTuple(args, "s", &value)) {
        return nullptr;
    }

    HexadecimalStringObjectHandle* hex = nullptr;
    error_type create_err = without_gil([value, &hex] {
        return HexadecimalStringObject_CreateFromDecodedString(value, &hex);
    });
    if (create_err != VANILLAPDF_ERROR_SUCCESS) {
        return raise_last_error(create_err, "HexadecimalStringObject_CreateFromDecodedString");
    }
    SCOPE_GUARD([hex] { release_without_gil(HexadecimalStringObject_Release, hex); });

    StringObjectHandle* string = nullptr;
    error_type to_string_err = without_gil([hex, &string] {
        return HexadecimalStringObject_ToStringObject(hex, &string);
    });
    if (to_string_err != VANILLAPDF_ERROR_SUCCESS) {
        return raise_last_error(to_string_err, "HexadecimalStringObject_ToStringObject");
    }
    SCOPE_GUARD([string] { release_without_gil(StringObject_Release, string); });

    ObjectHandle* object = nullptr;
    error_type to_object_err = without_gil([string, &object] {
        return StringObject_ToObject(string, &object);
    });
    if (to_object_err != VANILLAPDF_ERROR_SUCCESS) {
        return raise_last_error(to_object_err, "StringObject_ToObject");
    }

    return object_capsule_from_handle(object);
}
