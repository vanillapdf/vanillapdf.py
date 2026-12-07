#define PY_SSIZE_T_CLEAN

#include <Python.h>

#include <vanillapdf/c_values.h>
#include <vanillapdf/semantics/c_catalog.h>
#include <vanillapdf/semantics/c_page_tree.h>

#include "semantics/catalog.h"
#include "semantics/page_tree.h"
#include "semantics/interactive_form.h"
#include "common.h"

static const char* const CATALOG_CAPSULE = "VanillaPDF.Catalog";

PyObject* catalog_capsule_from_handle(CatalogHandle* handle) {
    return capsule_new(handle, CATALOG_CAPSULE, RELEASE_FN(Catalog_Release));
}

PyObject* catalog_get_pages(PyObject* self, PyObject* args) {
    PyObject* capsule = nullptr;
    if (!PyArg_ParseTuple(args, "O", &capsule)) {
        return nullptr;
    }

    auto catalog = capsule_cast<CatalogHandle>(capsule, CATALOG_CAPSULE);
    if (!catalog) {
        return nullptr;
    }

    PageTreeHandle* pages = nullptr;
    error_type err = without_gil([catalog = catalog.get(), &pages] {
        return Catalog_GetPages(catalog, &pages);
    });
    if (err != VANILLAPDF_ERROR_SUCCESS) {
        return raise_last_error(err, "Catalog_GetPages");
    }

    return page_tree_capsule_from_handle(pages);
}

PyObject* catalog_get_acro_form(PyObject* self, PyObject* args) {
    PyObject* capsule = nullptr;
    if (!PyArg_ParseTuple(args, "O", &capsule)) {
        return nullptr;
    }

    auto catalog = capsule_cast<CatalogHandle>(capsule, CATALOG_CAPSULE);
    if (!catalog) {
        return nullptr;
    }

    InteractiveFormHandle* form = nullptr;
    error_type err = without_gil([catalog = catalog.get(), &form] {
        return Catalog_GetAcroForm(catalog, &form);
    });
    if (is_missing_error(err)) {
        Py_RETURN_NONE;
    }
    if (err != VANILLAPDF_ERROR_SUCCESS) {
        return raise_last_error(err, "Catalog_GetAcroForm");
    }

    return interactive_form_capsule_from_handle(form);
}

PyObject* catalog_release(PyObject* self, PyObject* args) {
    PyObject* capsule = nullptr;
    if (!PyArg_ParseTuple(args, "O", &capsule)) {
        return nullptr;
    }

    return capsule_release(capsule, CATALOG_CAPSULE);
}
