# Publicación primaria de ORBIT-A

Los tres monolíticos deben acompañar al paquete compacto en el respaldo durable. El índice final registra la identidad de campaña, el tamaño y el SHA-256 de cada publicación. Para comprobar la publicación íntegra con el verificador del banco, disponer los tres archivos junto al índice en un directorio de auditoría.

| Protocolo | Archivo | UUID de campaña | Bytes | SHA-256 |
|---|---|---|---:|---|
| E1 | e1.json | 4e8a1c74-a5f3-5bcf-829c-7f702bf53fbd | 164.420.524 | `6519b2a9aa4d88179600224392852e4ea4089c25cf9fa56827e31c18eccb6ef1` |
| E2 | e2.json | c2ebf4fd-4ca8-521b-9116-3eb77d472aeb | 37.532.160.373 | `5fea1315e50a20add221a32b23ffbc2a05cb0d12e7c7773e3219c1f97efd0eb8` |
| E3 | e3.json | 4299b796-ae7e-5d4b-9ff2-c6bbb83f6486 | 164.427.271 | `fb14a71ef5c61d6a6848f4aab521d17a621b7c6cb5f61f52a6c2797689d5d986` |

Rutas de origen desde la raíz del repositorio:

- `workspace/runs/alessi-orbit-a-integral-20261122/orbit-a/publicacion/e1.json`
- `workspace/runs/alessi-orbit-a-integral-20261122/orbit-a/publicacion/e2.json`
- `workspace/runs/alessi-orbit-a-integral-20261122/orbit-a/publicacion/e3.json`

Las proyecciones verificadas incluidas permiten reconstruir las figuras sin acceder a esos archivos. Consultar el manifest global para el resultado del cotejo de bytes de las publicaciones primarias.
