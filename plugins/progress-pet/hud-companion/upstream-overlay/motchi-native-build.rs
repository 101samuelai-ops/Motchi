fn main() {
    if std::env::var("CARGO_CFG_TARGET_OS").as_deref() == Ok("macos") {
        use std::{path::PathBuf, process::Command};
        let out = PathBuf::from(std::env::var_os("OUT_DIR").expect("Cargo OUT_DIR"));
        let arch = match std::env::var("CARGO_CFG_TARGET_ARCH").as_deref() {
            Ok("aarch64") => "arm64",
            Ok("x86_64") => "x86_64",
            _ => panic!("Unsupported macOS architecture"),
        };
        let object = out.join("claude_free_notice.o");
        let archive = out.join("libmotchi_claude_notice.a");
        let compiled = Command::new("xcrun")
            .args(["clang", "-arch", arch, "-mmacosx-version-min=12.0", "-fobjc-arc",
                "-c", "src/claude_free_notice.m", "-o"])
            .arg(&object)
            .status()
            .expect("Run clang for Claude quota notice");
        assert!(compiled.success(), "Compile Claude quota notice");
        let archived = Command::new("xcrun")
            .args(["libtool", "-static", "-o"])
            .arg(archive)
            .arg(object)
            .status()
            .expect("Archive Claude quota notice");
        assert!(archived.success(), "Link Claude quota notice");
        println!("cargo:rerun-if-changed=src/claude_free_notice.m");
        println!("cargo:rustc-link-search=native={}", out.display());
        println!("cargo:rustc-link-lib=static=motchi_claude_notice");
        println!("cargo:rustc-link-lib=framework=AppKit");
        println!("cargo:rustc-link-lib=framework=ApplicationServices");
    }
    tauri_build::build()
}
