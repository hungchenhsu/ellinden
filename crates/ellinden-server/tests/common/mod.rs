use std::{
    net::TcpListener,
    process::{Child, Command, Stdio},
    time::Duration,
};

use bucket::Bucket;
use ellinden_backend_enroute::EnrouteBackend;

pub struct Server {
    child: Child,
    _directory: tempfile::TempDir,
    bucket: Bucket,
    pub git: String,
    #[allow(dead_code)]
    pub api: String,
    pub backend: EnrouteBackend,
}

impl Drop for Server {
    fn drop(&mut self) {
        let _ = self.child.kill();
        let _ = self.child.wait();
    }
}

impl Server {
    #[allow(dead_code)]
    pub fn layer_files(&self, repository: &str) -> Vec<String> {
        let mut files = self
            .bucket
            .list(&format!("data/repos/{repository}/layers/"));
        files.retain(|path| path.ends_with(".layer"));
        files
    }

    #[allow(dead_code)]
    pub async fn start() -> Self {
        Self::start_with_hooks(None).await
    }

    pub async fn start_with_hooks(hooks: Option<(&str, &str)>) -> Self {
        Self::start_with_options(hooks, false).await
    }

    pub async fn start_with_options(hooks: Option<(&str, &str)>, short_sweep: bool) -> Self {
        // Another process can take a port between choosing it and Enroute binding it.
        for _ in 0..5 {
            if let Some(server) = Self::try_start(hooks, short_sweep).await {
                return server;
            }
        }
        panic!("Enroute exited before readiness five times");
    }

    /// `None` when Enroute exits before it is ready.
    async fn try_start(hooks: Option<(&str, &str)>, short_sweep: bool) -> Option<Self> {
        let binary =
            std::env::var("ENROUTE_BIN").expect("ENROUTE_BIN must name the patched binary");
        let directory = tempfile::tempdir().unwrap();
        let sockets: Vec<_> = (0..3)
            .map(|_| TcpListener::bind("127.0.0.1:0").unwrap())
            .collect();
        let ports: Vec<_> = sockets
            .iter()
            .map(|socket| socket.local_addr().unwrap().port())
            .collect();
        let api = format!("http://127.0.0.1:{}", ports[0]);
        let git = format!("http://127.0.0.1:{}/", ports[1]);
        let config = directory.path().join("enroute.toml");
        let bucket = Bucket::for_root(directory.path());
        let mut contents = format!(
            "{bucket}[node]\ndata_dir = '{root}/node'\ninternal_listen = '127.0.0.1:{internal}'\ncpu_threads = 2\n[listen]\napi = '127.0.0.1:{api}'\ngit = '127.0.0.1:{git}'\n[git]\nallow_private_remotes = true\ncreate_on_push = false\n",
            bucket = bucket.config(),
            root = directory.path().display(),
            internal = ports[2],
            api = ports[0],
            git = ports[1],
        );
        if short_sweep || bucket.is_remote() {
            contents.push_str("[layers]\ninline_layer = 0\n");
        }
        if short_sweep {
            contents.push_str("sweep_interval = '100ms'\nsweep_retention = '300ms'\n");
        }
        if let Some((endpoint, pem)) = hooks {
            contents.push_str(&format!(
                "[hooks]\nenabled = ['authorize', 'visible_refs', 'pre_receive', 'post_receive']\nendpoint_url = '{endpoint}'\nsigning_key = '''{pem}'''\n"
            ));
        }
        std::fs::write(&config, contents).unwrap();
        drop(sockets);
        let mut child = Command::new(binary)
            .args(["--config", &format!("file://{}", config.display()), "serve"])
            .stdout(Stdio::null())
            .stderr(Stdio::inherit())
            .spawn()
            .unwrap();
        for _ in 0..100 {
            if let Ok(backend) = EnrouteBackend::connect(&api, &git, None).await {
                return Some(Self {
                    child,
                    _directory: directory,
                    bucket,
                    git,
                    api,
                    backend,
                });
            }
            if child.try_wait().unwrap().is_some() {
                return None;
            }
            tokio::time::sleep(Duration::from_millis(100)).await;
        }
        let _ = child.kill();
        let _ = child.wait();
        panic!("Enroute did not become ready");
    }
}

pub mod bucket;
pub mod metadata;
