"""Short-lived linear surfaces, including XMedia's Y, U and V planes.

The game alternates the same two sets of physical pages. A held frame
must not extend the cache lifetime for the next image. Check the complete
plane when it is sampled again, even after a static logo or a video seek.
"""
from uniforms import apply


def draws(s):
    a=s.index('    if (textura.fotograma == fotograma_) {')
    b=s.index('    textura.huella = huella;',a)
    region=s[a:b]
    backoff='textura.intervalo = std::min<uint32_t>(textura.intervalo * 2, 32);'
    assert region.count(backoff)==3
    region=region.replace(backoff,
        'textura.intervalo = movingPlane ? 1u : std::min<uint32_t>(textura.intervalo * 2, 32);')
    region=apply(region,
      ('    if (textura.fotograma == fotograma_) {',
       '''    // R8 linear planes are rewritten in place by the video decoder.
    const bool movingPlane=!mosaico_textura && formato==2 && !volumen && !cubo && textura.niveles==1;
    if (textura.fotograma == fotograma_) {'''),
      ('    if (textura.imagen.preparada && fotograma_ < textura.siguiente) {',
       '    if (!movingPlane && textura.imagen.preparada && fotograma_ < textura.siguiente) {'),
      ('const bool con_muestra = extension > 65536', 'const bool con_muestra = !movingPlane && extension > 65536'),
      ('if (presupuesto_huellas_ && textura.imagen.preparada', 'if (!movingPlane && presupuesto_huellas_ && textura.imagen.preparada'),
      ('if (!bc_cpu && formato != 58 && formato != 22 && !textura.imagen.preparada',
       'if (!movingPlane && !bc_cpu && formato != 58 && formato != 22 && !textura.imagen.preparada'))
    return s[:a]+region+s[b:]
