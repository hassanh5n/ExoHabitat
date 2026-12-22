import { Vector3 } from '@babylonjs/core/Maths/math.vector'
import { Color4 } from '@babylonjs/core/Maths/math.color'
import { ShaderMaterial } from '@babylonjs/core/Materials/shaderMaterial'
import { CreateSphere } from '@babylonjs/core/Meshes/Builders/sphereBuilder'
import { DirectionalLight } from '@babylonjs/core/Lights/directionalLight'
import { HemisphericLight } from '@babylonjs/core/Lights/hemisphericLight'
import { Scene } from '@babylonjs/core/scene'
import type { WorldConfig } from '@/types/contracts'
import { rgb } from './parts'

// site_scout.DEFAULT_SUN in the same left-handed survey frame.
export const sunlight = new Vector3(1, 0.3, 0.25).normalize()

const noise = `
float hash(vec2 p) {
  vec3 p3=fract(vec3(p.xyx)*.1031);
  p3+=dot(p3,p3.yzx+33.33);
  return fract((p3.x+p3.y)*p3.z);
}
float noise(vec2 p) {
  vec2 i=floor(p), f=fract(p);
  f=f*f*(3.-2.*f);
  return mix(mix(hash(i),hash(i+vec2(1,0)),f.x),mix(hash(i+vec2(0,1)),hash(i+1.),f.x),f.y);
}
float clouds(vec2 p) {
  float v=0.;
  for(int i=0;i<5;i++){v+=noise(p)*exp2(-float(i)-1.);p=mat2(1.9,.76,-.76,1.9)*p;}
  return v;
}
vec3 bands(vec3 n,float kind) {
  vec2 p=n.xy;
  float storm=clouds(p*6.);
  float belts=clouds(vec2(p.x+storm,p.y*32.+storm*2.));
  if(kind==1.) return mix(mix(vec3(.035,.22,.52),vec3(.39,.58,.4),smoothstep(.47,.52,storm)),vec3(.9,.96,1.),smoothstep(.46,.72,clouds(p*14.+belts)));
  if(kind==3.) return mix(vec3(.04,.13,.28),vec3(.36,.79,.87),belts*storm+storm*.6);
  if(kind==4.) return mix(vec3(.96,.2,.025),vec3(1.,.97,.57),.2+storm*.6+noise(p*125.)*.36);
  vec3 c=mix(vec3(.48,.21,.1),vec3(1.,.9,.72),smoothstep(.24,.67,belts));
  float spot=length((p-vec2(.29,-.31))*vec2(6.,11.));
  return mix(c,vec3(.84,.34,.17),1.-smoothstep(.4,1.,spot+storm*.35));
}`

const vertexSource = `precision highp float;
attribute vec3 position;
uniform mat4 worldViewProjection;
varying vec3 local;
void main(){local=position;gl_Position=worldViewProjection*vec4(position,1.);}`
const skySource = `precision highp float;
varying vec3 local;
uniform vec3 zenith,horizon,sun,tint;
uniform float air,disc,body,deck,time;
${noise}
void main(){
  vec3 d=normalize(local);
  float h=max(d.y,0.);
  vec3 c=mix(horizon,zenith,pow(smoothstep(.0,.94,h),.55));
  if(air<.5){
    vec2 uv=vec2(atan(d.z,d.x),asin(d.y))*340.;
    float sparkle=hash(floor(uv));
    c+=vec3(.83,.9,1.)*smoothstep(.987,1.,sparkle)*(1.-smoothstep(.05,.43,length(fract(uv)-.5)));
    if(body>0.){
      vec3 center=normalize(vec3(.64,.185,.78));
      vec3 x=normalize(cross(vec3(0,1,0),center));
      vec2 p=vec2(dot(d,x),dot(d,cross(center,x)))/(body==1.?.077:.156);
      float r=length(p);
      if(dot(center,d)>0.){
        if(r<1.){
          vec3 n=vec3(p,sqrt(1.-r*r));
          c=bands(n,body)*(.09+.97*max(0.,dot(n,normalize(vec3(.8,.4,.4)))));
          c+=vec3(.43,.66,.93)*pow(r,18.)*.56;
        }else c+=vec3(.27,.44,.64)*exp((1.-r)*29.);
      }
    }
  }else{
    vec2 wind=d.xz*vec2(3.,4.)+vec2(time*.004,d.y*17.);
    float haze=clouds(wind+.6*clouds(wind*.67));
    float veil=smoothstep(.12,.85,haze)*exp(-h*3.);
    c=mix(c,tint,.15*veil+.21*exp(-h*6.));
    c+=.07*(haze-.46);
    if(deck>.5 && d.y<.02){
      vec2 p=d.xz/(.06+abs(d.y))+vec2(time*.027,0.);
      float f=clouds(p*2.)+.28*clouds(p*9.);
      c=mix(c,mix(vec3(.73,.51,.24),vec3(1.,.99,.9),f),smoothstep(-.02,.22,-d.y));
    }
  }
  float s=length(sun-d);
  c+=tint*(.45*exp(-3.1*s)*air+.33*exp(-39.*s)+1.-smoothstep(disc,disc+.002,s));
  c+=(hash(gl_FragCoord.xy)-.5)/255.;
  gl_FragColor=vec4(c,1.);
}`

export function atmosphere(scene: Scene, world: WorldConfig, orbit: boolean, deck: boolean) {
  const v = world.visuals
  const sky = CreateSphere('sky', { diameter: 950, segments: 32 }, scene)
  sky.infiniteDistance = true
  sky.isPickable = false
  sky.applyFog = false
  const shader = new ShaderMaterial(
    'sky gradient',
    scene,
    { vertexSource, fragmentSource: skySource },
    {
      attributes: ['position'],
      uniforms: [
        'worldViewProjection',
        'zenith',
        'horizon',
        'sun',
        'tint',
        'air',
        'disc',
        'body',
        'deck',
        'time',
      ],
    },
  )
  shader.backFaceCulling = false
  const air = !orbit && v.sky_horizon_hex !== '#000000'
  shader.setColor3('zenith', rgb(orbit ? '#02030A' : v.sky_zenith_hex))
  shader.setColor3('horizon', rgb(orbit ? '#080B16' : v.sky_horizon_hex))
  shader.setVector3('sun', sunlight)
  shader.setColor3('tint', rgb(v.sun_color_hex))
  shader.setFloat('disc', 0.016 * v.sun_angular_scale)
  shader.setFloat('air', Number(air))
  shader.setFloat('deck', Number(deck))
  shader.setFloat('body', v.skybox_body === 'EARTH' ? 1 : v.skybox_body === 'JUPITER' ? 2 : 0)
  sky.material = shader
  scene.clearColor = Color4.FromColor3(rgb(v.fog_color_hex))
  if (!orbit && v.fog_density) {
    scene.fogMode = Scene.FOGMODE_EXP2
    scene.fogColor = rgb(v.fog_color_hex)
    scene.fogDensity = v.fog_density
  }
  const sun = new DirectionalLight('star', sunlight.negate(), scene)
  sun.diffuse = rgb(v.sun_color_hex)
  // Compensate for diffuse normalization in the PBR materials. These are
  // display lighting values, independent of the simulation's solar flux.
  sun.intensity = v.sun_intensity * 2.35
  const fill = new HemisphericLight('sky fill', Vector3.Up(), scene)
  fill.diffuse = rgb(air ? '#FFF2E7' : '#D7E6FF')
  fill.groundColor = rgb(air ? v.ground_albedo_hex : '#454959').scale(.56)
  fill.intensity = world.world_id === 'moon' ? 0.38 : air ? 0.92 : 0.72
  if (orbit) {
    const planet = CreateSphere('orbital target', { diameter: 10, segments: 80 }, scene)
    const globe = new ShaderMaterial(
      'planet',
      scene,
      {
        vertexSource,
        fragmentSource: `
      precision highp float;
      varying vec3 local;
      uniform float kind;
      uniform vec3 sun;
      ${noise}
      void main(){
        vec3 n=normalize(local);
        vec3 c=bands(n,kind);
        float shade=.07+.98*max(0.,dot(n,sun));
        gl_FragColor=vec4(c*(kind==4.?1.:shade),1.);
      }`,
      },
      { attributes: ['position'], uniforms: ['worldViewProjection', 'kind', 'sun'] },
    )
    globe.setFloat('kind', world.body_class === 'STAR' ? 4 : world.body_class === 'SUB_NEPTUNE' ? 3 : 2)
    globe.setVector3('sun', sunlight)
    planet.material = globe
    planet.rotation.z = 0.16
  }
  return { sun, update: (time: number) => shader.setFloat('time', time) }
}
