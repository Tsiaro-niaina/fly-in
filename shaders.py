"""GLSL shaders shared by the Ursina views."""

import ursina as u


DRONE_SHADER = u.Shader(
    language=u.Shader.GLSL,
    vertex='''
        #version 130
        uniform mat4 p3d_ModelViewProjectionMatrix;
        in vec4 p3d_Vertex;
        in vec2 p3d_MultiTexCoord0;
        out vec2 uv;

        void main() {
            gl_Position = p3d_ModelViewProjectionMatrix * p3d_Vertex;
            uv = p3d_MultiTexCoord0;
        }
    ''',
    fragment='''
        #version 130
        uniform sampler2D p3d_Texture0;
        in vec2 uv;
        out vec4 pixel;

        void main() {
            vec4 original = texture(p3d_Texture0, uv);
            float gray = dot(original.rgb, vec3(0.2126, 0.7152, 0.0722));
            vec3 muted = mix(vec3(gray), original.rgb, 0.72);
            pixel = vec4(mix(muted, vec3(0.80, 0.77, 0.62), 0.06),
                         original.a);
        }
    ''',
)


ROUTE_SHADER = u.Shader(
    language=u.Shader.GLSL,
    vertex=DRONE_SHADER.vertex,
    fragment='''
        #version 130
        uniform vec4 p3d_ColorScale;
        in vec2 uv;
        out vec4 pixel;

        void main() {
            float distanceToEdge = 0.25 - abs(uv.y - 0.5);
            float coverage = clamp(distanceToEdge / fwidth(uv.y) + 0.5,
                                   0.0, 1.0);
            pixel = vec4(p3d_ColorScale.rgb, p3d_ColorScale.a * coverage);
        }
    ''',
)


GLYPH_SHADER = u.Shader(
    language=u.Shader.GLSL,
    vertex='''
        #version 130
        uniform mat4 p3d_ModelViewProjectionMatrix;
        in vec4 p3d_Vertex;
        in vec2 p3d_MultiTexCoord0;
        in vec4 p3d_Color;
        out vec2 uvs;
        out vec4 vertex_color;

        void main() {
            gl_Position = p3d_ModelViewProjectionMatrix * p3d_Vertex;
            uvs = p3d_MultiTexCoord0;
            vertex_color = p3d_Color;
        }
    ''',
    fragment='''
        #version 140
        uniform sampler2D p3d_Texture0;
        in vec2 uvs;
        in vec4 vertex_color;
        out vec4 pixel;

        void main() {
            float coverage = texture(p3d_Texture0, uvs).a;
            pixel = vec4(vertex_color.rgb, vertex_color.a * coverage);
        }
    ''',
)
