//! Broadsword's renderer (Stage 4). Drawing is software, into a `Framebuffer`. The Lambert path
//! (`Renderer::render`) uses only the standard library. The PBR path (`Renderer::render_pbr`) and the
//! glTF loader use the `gltf` crate. See README.md and `docs/API.md`.

pub mod brdf;
pub mod camera;
pub mod color;
pub mod framebuffer;
pub mod gltf_load;
pub mod ibl;
pub mod math;
pub mod mesh;
pub mod pbr;
pub mod raster;
pub mod replay;
pub mod scene;
#[cfg(windows)]
pub mod window;

pub use camera::{draw_line_3d, draw_point_3d, Camera, FlyInput};
pub use framebuffer::{Framebuffer, FramebufferError};
pub use math::{Mat4, Vec3};
pub use gltf_load::{load_gltf, GltfError, GltfPrimitive};
pub use mesh::{car_body_mesh, car_mesh, car_wheel_centres, ground_plane_mesh, uv_sphere_mesh, wheel_mesh, Mesh, ObjError};
pub use pbr::{AntiAlias, Coverage, Hemisphere, ImageLight, PbrLight, PbrMaterial, PbrObject, PbrScene, RgbaTexture};
pub use raster::{
    caster_sphere, fill_triangle, FrameStats, Light, Object, RenderError, Renderer, Scene, ShadowSettings, Sides,
};
pub use replay::{draw_frame, Trajectory};
pub use scene::wire_cube;
