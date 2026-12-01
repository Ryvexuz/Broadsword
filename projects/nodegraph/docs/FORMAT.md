# Graph file format, schema 1

UTF-8, LF line ends, one trailing newline. A CR, or any other control character, is an error. Fields are comma separated. A parameter list uses `name=value` pairs separated by `;`.

A name may not be empty, may not contain a comma, a semicolon, a backslash, or a control character, and may not have `:` as its second character (that is a drive letter).

Ids in a file are `1`, `2`, `3`, ... in the order the node lines appear. The writer emits that order.

```
schema=1
kind=graph
nodes
id,type,x,y,params
edges
fromId.port,toId.port
exports
name,node,port,in|out,type
```

`kind` is `graph` or `subgraph`. `type` on an export is `bool`, `int`, `f64`, `text`, or `image`.

Numbers are finite. `NaN` and `inf` are errors. An `f64` parameter is decoded with the parameter's declared type, so `3` is the float 3 when the parameter is `f64`, and the integer 3 when it is `int`. The writer uses the shortest round-trip decimal, and `0` for zero.

Unknown `schema` is an error. A change to a field is a schema bump: another repo may store these files.
