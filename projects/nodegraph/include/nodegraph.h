#ifndef NODEGRAPH_H
#define NODEGRAPH_H

#include <stddef.h>
#include <stdint.h>

#define NODEGRAPH_ABI_VERSION 1

uint32_t ng_abi_version(void);
uint64_t ng_graph_new(void);
int32_t ng_graph_free(uint64_t handle);
int32_t ng_add_node(uint64_t handle, const uint8_t *name, size_t name_len, float x, float y);
int32_t ng_set_param_f64(uint64_t handle, uint32_t node, double value);
int32_t ng_connect(uint64_t handle, uint32_t from, uint32_t to);
int32_t ng_eval_f64(uint64_t handle, uint32_t node, double *out);
int32_t ng_last_error(uint8_t *buf, size_t len);

#endif
