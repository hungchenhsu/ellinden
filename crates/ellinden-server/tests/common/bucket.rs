//! Where a disposable Enroute keeps its objects: a directory beside its node
//! state, or a prefix of its own in the S3-compatible bucket that
//! `ELLINDEN_TEST_BUCKET` names (docs/development.md).
#![allow(dead_code)] // No test binary uses all of it.

use std::{
    path::{Path, PathBuf},
    process::Command,
};

pub enum Bucket {
    Directory(PathBuf),
    S3 {
        name: String,
        prefix: String,
        /// The URI's query, which holds Enroute's options for the store.
        options: String,
        endpoint: String,
    },
}

impl Bucket {
    /// The same root always gives the same bucket, so that a restarted Enroute
    /// finds its objects. Roots are temporary directories with random names.
    pub fn for_root(root: &Path) -> Self {
        let Ok(uri) = std::env::var("ELLINDEN_TEST_BUCKET") else {
            return Self::Directory(root.join("objects"));
        };
        // Never fall back to a directory: the run would claim a check it did not make.
        let (name, options) = uri
            .strip_prefix("s3://")
            .and_then(|rest| rest.split_once('?'))
            .expect("ELLINDEN_TEST_BUCKET must have the form s3://BUCKET?endpoint=URL&region=NAME");
        let endpoint = options
            .split('&')
            .find_map(|option| option.strip_prefix("endpoint="))
            .expect("ELLINDEN_TEST_BUCKET must name an endpoint");
        // The test binary's name without Cargo's hash comes first, so that CI can
        // check that every suite stored layers here.
        let binary = std::env::current_exe().unwrap();
        let binary = binary.file_stem().unwrap().to_str().unwrap();
        let suite = binary.rsplit_once('-').map_or(binary, |(suite, _)| suite);
        let root = root
            .to_str()
            .unwrap()
            .replace(|character: char| !character.is_ascii_alphanumeric(), "-");
        Self::S3 {
            name: name.into(),
            prefix: format!("{suite}/{}", root.trim_matches('-')),
            options: options.into(),
            endpoint: endpoint.into(),
        }
    }

    /// Enroute's `[bucket]` table, in the form that docs/object-storage.md gives.
    pub fn config(&self) -> String {
        match self {
            Self::Directory(path) => format!("[bucket]\nuri = 'file://{}'\n", path.display()),
            Self::S3 {
                name,
                prefix,
                options,
                ..
            } => format!(
                "[bucket]\nuri = 's3://{name}/{prefix}?{options}'\n[bucket.credentials]\naccess_key_id = '${{AWS_ACCESS_KEY_ID}}'\nsecret_access_key = '${{AWS_SECRET_ACCESS_KEY}}'\n"
            ),
        }
    }

    /// Whether tests must turn off inline layers. By default Enroute keeps a small
    /// layer in its log first, and most tests would end before one reached the store.
    pub fn is_remote(&self) -> bool {
        matches!(self, Self::S3 { .. })
    }

    /// The objects under a directory of the bucket, by their path in the bucket.
    pub fn list(&self, directory: &str) -> Vec<String> {
        match self {
            Self::Directory(root) => {
                let mut found = Vec::new();
                let mut pending = vec![root.join(directory)];
                while let Some(path) = pending.pop() {
                    for entry in std::fs::read_dir(path).into_iter().flatten().flatten() {
                        if entry.path().is_dir() {
                            pending.push(entry.path());
                        } else {
                            let path = entry.path();
                            let path = path.strip_prefix(root).unwrap();
                            found.push(path.to_str().unwrap().to_owned());
                        }
                    }
                }
                found.sort();
                found
            }
            Self::S3 { name, prefix, .. } => {
                let output = self.aws(&[
                    "s3api",
                    "list-objects-v2",
                    "--bucket",
                    name,
                    "--prefix",
                    &format!("{prefix}/{directory}"),
                    "--query",
                    "Contents[].Key",
                    "--output",
                    "text",
                ]);
                // An empty listing prints None. No key here contains white space.
                let mut found: Vec<_> = output
                    .split_whitespace()
                    .filter_map(|key| key.strip_prefix(&format!("{prefix}/")))
                    .map(str::to_owned)
                    .collect();
                found.sort();
                found
            }
        }
    }

    /// Copy every object into another deployment's empty bucket. Enroute must be
    /// stopped. A directory is part of the deployment's own tree and is copied with it.
    pub fn copy_to(&self, other: &Self) {
        if let (
            Self::S3 { name, prefix, .. },
            Self::S3 {
                name: other_name,
                prefix: other_prefix,
                ..
            },
        ) = (self, other)
        {
            self.aws(&[
                "s3",
                "cp",
                "--recursive",
                "--only-show-errors",
                &format!("s3://{name}/{prefix}/"),
                &format!("s3://{other_name}/{other_prefix}/"),
            ]);
        }
        let objects = self.list("");
        assert!(!objects.is_empty(), "the bucket holds nothing to copy");
        assert_eq!(objects, other.list(""));
    }

    fn aws(&self, arguments: &[&str]) -> String {
        let Self::S3 { endpoint, .. } = self else {
            unreachable!("a directory needs no client");
        };
        let output = Command::new("aws")
            .args(["--endpoint-url", endpoint, "--region", "us-east-1"])
            .args(arguments)
            .output()
            .expect("ELLINDEN_TEST_BUCKET needs the AWS command-line client");
        assert!(
            output.status.success(),
            "aws {arguments:?}: {}",
            String::from_utf8_lossy(&output.stderr)
        );
        String::from_utf8(output.stdout).unwrap()
    }
}
