import * as T from "three";

const dark = { value: false };
const stroke = { value: new T.Vector2() };

// The orthographic camera keeps the pen width constant as the arm moves.
const outline = new T.ShaderMaterial({
  side: T.BackSide,
  uniforms: { dark, stroke },
  vertexShader: `
    uniform vec2 stroke;
    void main() {
      vec4 p = projectionMatrix * modelViewMatrix * vec4(position, 1.0);
      vec3 outward = normal;
      #ifdef DRUM
        // Both faces at the rim must expand along the same line.
        outward = vec3(position.x, sign(position.y) * length(position.xz), position.z);
        outward /= max(length(position.xz), 1.0);
      #endif
      p.xy += (normalMatrix * outward).xy * stroke;
      gl_Position = p;
    }`,
  fragmentShader: `
    uniform bool dark;
    void main() {
      gl_FragColor = vec4(dark ? vec3(.78,.83,.88) : vec3(.18,.23,.29), 1.0);
    }`,
});

const drumOutline = outline.clone();
drumOutline.defines = { DRUM: 1 };
drumOutline.uniforms = outline.uniforms;

export function setPaper(width: number, height: number) {
  dark.value = document.documentElement.dataset.theme === "dark";
  stroke.value.set(2.3 / width, 2.3 / height);
}

export function inkEdges(model: T.Group) {
  const parts: T.Mesh[] = [];
  model.traverse(part => {
    if (part instanceof T.Mesh && part.material instanceof T.ShaderMaterial) parts.push(part);
  });
  for (const part of parts) {
    part.geometry.computeBoundingBox();
    const size = part.geometry.boundingBox!.getSize(new T.Vector3());
    if (size.length() <= 40 || !size.z) continue;
    const pen = part.geometry instanceof T.CylinderGeometry ? drumOutline : outline;
    part.add(new T.Mesh(part.geometry, pen));
  }
}

// Flat paper tones and diagonal pen strokes replace reflections and shadows.
export function sketch(tone: number) {
  return new T.ShaderMaterial({
    uniforms: { dark, tone: { value: tone } },
    vertexShader: `
      varying vec3 direction;
      void main() {
        direction = normalMatrix * normal;
        gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0);
      }`,
    fragmentShader: `
      uniform bool dark;
      uniform float tone;
      varying vec3 direction;
      void main() {
        vec3 paper = dark ? vec3(.15,.18,.22) : vec3(.99,.995,1.0);
        vec3 ink = dark ? vec3(.80,.85,.90) : vec3(.17,.22,.27);
        vec3 n = normalize(direction);
        float side = 1.0 - smoothstep(.48,.76, n.z + .32*n.y);
        float stripe = abs(fract((gl_FragCoord.x - gl_FragCoord.y) / 12.0) - .5);
        float hatch = 1.0 - smoothstep(.02,.14,stripe);
        float shade = tone + side * (.065 + .28*hatch);
        gl_FragColor = vec4(mix(paper, ink, min(shade, 1.0)), 1.0);
      }`,
  });
}
