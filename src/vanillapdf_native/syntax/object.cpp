#define PY_SSIZE_T_CLEAN

#include <Python.h>

#include <vanillapdf/c_values.h>
#include <vanillapdf/syntax/c_object.h>

#include "syntax/object.h"
#include "utils/buffer.h"
#include "common.h"

const char* const OBJECT_CAPSULE = "VanillaPDF.Object";

PyObject* object_capsule_from_handle(ObjectHandle* handle) {
    return capsule_new(handle, OBJECT_CAPSULE, RELEASE_FN(Object_Release));
}

PyObject* object_get_object_type(PyObject* self, PyObject* args) {
    PyObject* capsule = nullptr;
    if (!PyArg_ParseTuple(args, "O", &capsule)) {
        return nullptr;
    }

    auto object = capsule_cast<ObjectHandle>(capsule, OBJECT_CAPSULE);
    if (!object) {
        return nullptr;
    }

    ObjectType type = ObjectType_Undefined;
    error_type err = without_gil([object = object.get(), &type] {
        return Object_GetObjectType(object, &type);
    });
    if (err != VANILLAPDF_ERROR_SUCCESS) {
        return raise_last_error(err, "Object_GetObjectType");
    }

    return to_python(type);
}

PyObject* object_type_name(PyObject* self, PyObject* args) {
    int type_value = 0;
    if (!PyArg_ParseTuple(args, "i", &type_value)) {
        return nullptr;
    }

    ObjectType type = static_cast<ObjectType>(type_value);
    string_type name = nullptr;
    error_type err = without_gil([type, &name] {
        return Object_TypeName(type, &name);
    });
    if (err != VANILLAPDF_ERROR_SUCCESS) {
        return raise_last_error(err, "Object_TypeName");
    }

    return PyUnicode_FromString(name);
}

PyObject* object_get_offset(PyObject* self, PyObject* args) {
    PyObject* capsule = nullptr;
    if (!PyArg_ParseTuple(args, "O", &capsule)) {
        return nullptr;
    }

    auto object = capsule_cast<ObjectHandle>(capsule, OBJECT_CAPSULE);
    if (!object) {
        return nullptr;
    }

    offset_type offset = 0;
    error_type err = without_gil([object = object.get(), &offset] {
        return Object_GetOffset(object, &offset);
    });
    if (err != VANILLAPDF_ERROR_SUCCESS) {
        return raise_last_error(err, "Object_GetOffset");
    }

    return to_python(offset);
}

PyObject* object_is_indirect(PyObject* self, PyObject* args) {
    PyObject* capsule = nullptr;
    if (!PyArg_ParseTuple(args, "O", &capsule)) {
        return nullptr;
    }

    auto object = capsule_cast<ObjectHandle>(capsule, OBJECT_CAPSULE);
    if (!object) {
        return nullptr;
    }

    boolean_type indirect = VANILLAPDF_RV_FALSE;
    error_type err = without_gil([object = object.get(), &indirect] {
        return Object_IsIndirect(object, &indirect);
    });
    if (err != VANILLAPDF_ERROR_SUCCESS) {
        return raise_last_error(err, "Object_IsIndirect");
    }

    if (indirect == VANILLAPDF_RV_TRUE) {
        Py_RETURN_TRUE;
    }
    Py_RETURN_FALSE;
}

PyObject* object_get_object_number(PyObject* self, PyObject* args) {
    PyObject* capsule = nullptr;
    if (!PyArg_ParseTuple(args, "O", &capsule)) {
        return nullptr;
    }

    auto object = capsule_cast<ObjectHandle>(capsule, OBJECT_CAPSULE);
    if (!object) {
        return nullptr;
    }

    biguint_type number = 0;
    error_type err = without_gil([object = object.get(), &number] {
        return Object_GetObjectNumber(object, &number);
    });
    if (err != VANILLAPDF_ERROR_SUCCESS) {
        return raise_last_error(err, "Object_GetObjectNumber");
    }

    return to_python(number);
}

PyObject* object_get_generation_number(PyObject* self, PyObject* args) {
    PyObject* capsule = nullptr;
    if (!PyArg_ParseTuple(args, "O", &capsule)) {
        return nullptr;
    }

    auto object = capsule_cast<ObjectHandle>(capsule, OBJECT_CAPSULE);
    if (!object) {
        return nullptr;
    }

    ushort_type generation = 0;
    error_type err = without_gil([object = object.get(), &generation] {
        return Object_GetGenerationNumber(object, &generation);
    });
    if (err != VANILLAPDF_ERROR_SUCCESS) {
        return raise_last_error(err, "Object_GetGenerationNumber");
    }

    return to_python(generation);
}

PyObject* object_to_string(PyObject* self, PyObject* args) {
    PyObject* capsule = nullptr;
    if (!PyArg_ParseTuple(args, "O", &capsule)) {
        return nullptr;
    }

    auto object = capsule_cast<ObjectHandle>(capsule, OBJECT_CAPSULE);
    if (!object) {
        return nullptr;
    }

    BufferHandle* buffer = nullptr;
    error_type err = without_gil([object = object.get(), &buffer] {
        return Object_ToString(object, &buffer);
    });
    if (err != VANILLAPDF_ERROR_SUCCESS) {
        return raise_last_error(err, "Object_ToString");
    }

    return buffer_capsule_from_handle(buffer);
}

PyObject* object_to_pdf(PyObject* self, PyObject* args) {
    PyObject* capsule = nullptr;
    if (!PyArg_ParseTuple(args, "O", &capsule)) {
        return nullptr;
    }

    auto object = capsule_cast<ObjectHandle>(capsule, OBJECT_CAPSULE);
    if (!object) {
        return nullptr;
    }

    BufferHandle* buffer = nullptr;
    error_type err = without_gil([object = object.get(), &buffer] {
        return Object_ToPdf(object, &buffer);
    });
    if (err != VANILLAPDF_ERROR_SUCCESS) {
        return raise_last_error(err, "Object_ToPdf");
    }

    return buffer_capsule_from_handle(buffer);
}

PyObject* object_release(PyObject* self, PyObject* args) {
    PyObject* capsule = nullptr;
    if (!PyArg_ParseTuple(args, "O", &capsule)) {
        return nullptr;
    }

    return capsule_release(capsule, OBJECT_CAPSULE);
}
