#define PY_SSIZE_T_CLEAN

#include <Python.h>

#include <vanillapdf/c_values.h>
#include <vanillapdf/utils/c_buffer.h>
#include <vanillapdf/utils/c_input_output_stream.h>

#include "utils/input_output_stream.h"
#include "utils/buffer.h"
#include "common.h"

static const char* const INPUT_OUTPUT_STREAM_CAPSULE = "VanillaPDF.InputOutputStream";

PyObject* input_output_stream_create_from_memory(PyObject* self, PyObject* args) {
    InputOutputStreamHandle* handle = nullptr;
    error_type err = without_gil([&handle] {
        return InputOutputStream_CreateFromMemory(&handle);
    });
    if (err != VANILLAPDF_ERROR_SUCCESS) {
        return raise_last_error(err, "InputOutputStream_CreateFromMemory");
    }

    return capsule_new(handle, INPUT_OUTPUT_STREAM_CAPSULE, RELEASE_FN(InputOutputStream_Release));
}

PyObject* input_output_stream_read_buffer(PyObject* self, PyObject* args) {
    PyObject* capsule = nullptr;
    long long length = 0;
    if (!PyArg_ParseTuple(args, "OL", &capsule, &length)) {
        return nullptr;
    }

    auto handle =
        capsule_cast<InputOutputStreamHandle>(capsule, INPUT_OUTPUT_STREAM_CAPSULE);
    if (!handle) {
        return nullptr;
    }

    bigint_type read_length = 0;
    if (safe_convert(length, &read_length) < 0) {
        return nullptr;
    }

    BufferHandle* buffer = nullptr;
    error_type err = without_gil([handle = handle.get(), read_length, &buffer] {
        return InputOutputStream_ReadBuffer(handle, read_length, &buffer);
    });
    if (err != VANILLAPDF_ERROR_SUCCESS) {
        return raise_last_error(err, "InputOutputStream_ReadBuffer");
    }

    return buffer_capsule_from_handle(buffer);
}

PyObject* input_output_stream_get_input_position(PyObject* self, PyObject* args) {
    PyObject* capsule = nullptr;
    if (!PyArg_ParseTuple(args, "O", &capsule)) {
        return nullptr;
    }

    auto handle =
        capsule_cast<InputOutputStreamHandle>(capsule, INPUT_OUTPUT_STREAM_CAPSULE);
    if (!handle) {
        return nullptr;
    }

    offset_type value = 0;
    error_type err = without_gil([handle = handle.get(), &value] {
        return InputOutputStream_GetInputPosition(handle, &value);
    });
    if (err != VANILLAPDF_ERROR_SUCCESS) {
        return raise_last_error(err, "InputOutputStream_GetInputPosition");
    }

    return to_python(value);
}

PyObject* input_output_stream_set_input_position(PyObject* self, PyObject* args) {
    PyObject* capsule = nullptr;
    long long position = 0;
    if (!PyArg_ParseTuple(args, "OL", &capsule, &position)) {
        return nullptr;
    }

    auto handle =
        capsule_cast<InputOutputStreamHandle>(capsule, INPUT_OUTPUT_STREAM_CAPSULE);
    if (!handle) {
        return nullptr;
    }

    offset_type value = 0;
    if (safe_convert(position, &value) < 0) {
        return nullptr;
    }

    error_type err = without_gil([handle = handle.get(), value] {
        return InputOutputStream_SetInputPosition(handle, value);
    });
    if (err != VANILLAPDF_ERROR_SUCCESS) {
        return raise_last_error(err, "InputOutputStream_SetInputPosition");
    }

    Py_RETURN_NONE;
}

PyObject* input_output_stream_get_output_position(PyObject* self, PyObject* args) {
    PyObject* capsule = nullptr;
    if (!PyArg_ParseTuple(args, "O", &capsule)) {
        return nullptr;
    }

    auto handle =
        capsule_cast<InputOutputStreamHandle>(capsule, INPUT_OUTPUT_STREAM_CAPSULE);
    if (!handle) {
        return nullptr;
    }

    offset_type value = 0;
    error_type err = without_gil([handle = handle.get(), &value] {
        return InputOutputStream_GetOutputPosition(handle, &value);
    });
    if (err != VANILLAPDF_ERROR_SUCCESS) {
        return raise_last_error(err, "InputOutputStream_GetOutputPosition");
    }

    return to_python(value);
}

PyObject* input_output_stream_write_buffer(PyObject* self, PyObject* args) {
    PyObject* capsule = nullptr;
    PyObject* buffer_capsule = nullptr;
    if (!PyArg_ParseTuple(args, "OO", &capsule, &buffer_capsule)) {
        return nullptr;
    }

    auto handle =
        capsule_cast<InputOutputStreamHandle>(capsule, INPUT_OUTPUT_STREAM_CAPSULE);
    if (!handle) {
        return nullptr;
    }

    auto buffer = capsule_cast<BufferHandle>(buffer_capsule, "VanillaPDF.Buffer");
    if (!buffer) {
        return nullptr;
    }

    error_type err = without_gil([handle = handle.get(), buffer = buffer.get()] {
        return InputOutputStream_WriteBuffer(handle, buffer);
    });
    if (err != VANILLAPDF_ERROR_SUCCESS) {
        return raise_last_error(err, "InputOutputStream_WriteBuffer");
    }

    Py_RETURN_NONE;
}

PyObject* input_output_stream_flush(PyObject* self, PyObject* args) {
    PyObject* capsule = nullptr;
    if (!PyArg_ParseTuple(args, "O", &capsule)) {
        return nullptr;
    }

    auto handle =
        capsule_cast<InputOutputStreamHandle>(capsule, INPUT_OUTPUT_STREAM_CAPSULE);
    if (!handle) {
        return nullptr;
    }

    error_type err = without_gil([handle = handle.get()] {
        return InputOutputStream_Flush(handle);
    });
    if (err != VANILLAPDF_ERROR_SUCCESS) {
        return raise_last_error(err, "InputOutputStream_Flush");
    }

    Py_RETURN_NONE;
}

PyObject* input_output_stream_release(PyObject* self, PyObject* args) {
    PyObject* capsule = nullptr;
    if (!PyArg_ParseTuple(args, "O", &capsule)) {
        return nullptr;
    }

    return capsule_release(capsule, INPUT_OUTPUT_STREAM_CAPSULE);
}
