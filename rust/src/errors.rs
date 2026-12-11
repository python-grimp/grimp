use crate::exceptions;
use pyo3::PyErr;
use pyo3::exceptions::{PyFileNotFoundError, PyUnicodeError, PyValueError};
use ruff_python_parser::ParseError as RuffParseError;
use thiserror::Error;

#[derive(Debug, Error)]
#[error("Module {0} is not present in the graph.")]
pub struct ModuleNotPresent(pub String);

impl From<ModuleNotPresent> for PyErr {
    fn from(value: ModuleNotPresent) -> Self {
        exceptions::ModuleNotPresent::new_err(value.to_string())
    }
}

#[derive(Debug, Error)]
pub enum GrimpError {
    #[error("Container {0} does not exist.")]
    NoSuchContainer(String),

    #[error("Modules overlap.")]
    ModulesOverlap,

    #[error("Modules overlap; you may ignore imports within {0} by passing ignore_overlap=True.")]
    ModulesOverlapSuggestIgnoreOverlap(String),

    #[error("ignore_overlap=True can only be used if as_packages=True.")]
    IgnoreOverlapWithoutPackages,

    #[error("{0} is not a valid module expression.")]
    InvalidModuleExpression(String),

    #[error("Error parsing python code (line {line_number}, text {text}).")]
    ParseError {
        module_filename: String,
        line_number: usize,
        text: String,
        #[source]
        parse_error: RuffParseError,
    },

    #[error("Could not use corrupt cache file {0}.")]
    CorruptCache(String),

    #[error("Cache file {0} was written by a different version of Grimp.")]
    CacheVersionMismatch(String),

    #[error("{0}")]
    FileNotFound(String),

    #[error("{0}")]
    UndecodableFile(String),
}

impl GrimpError {
    /// Drop any suggestion to pass `ignore_overlap=True`.
    ///
    /// Use this when the error comes back through a public function that has no
    /// `ignore_overlap` parameter, so the message doesn't suggest one that doesn't exist.
    pub fn without_ignore_overlap_suggestion(self) -> Self {
        match self {
            GrimpError::ModulesOverlapSuggestIgnoreOverlap(_) => GrimpError::ModulesOverlap,
            other => other,
        }
    }
}

pub type GrimpResult<T> = Result<T, GrimpError>;

impl From<GrimpError> for PyErr {
    fn from(value: GrimpError) -> Self {
        // A default mapping from `GrimpError`s to python exceptions.
        match value {
            GrimpError::NoSuchContainer(_) => {
                exceptions::NoSuchContainer::new_err(value.to_string())
            }
            GrimpError::ModulesOverlap
            | GrimpError::ModulesOverlapSuggestIgnoreOverlap(_)
            | GrimpError::IgnoreOverlapWithoutPackages => PyValueError::new_err(value.to_string()),
            GrimpError::InvalidModuleExpression(_) => {
                exceptions::InvalidModuleExpression::new_err(value.to_string())
            }
            GrimpError::ParseError {
                line_number, text, ..
            } => PyErr::new::<exceptions::ParseError, _>((line_number, text)),
            GrimpError::CorruptCache(_) => exceptions::CorruptCache::new_err(value.to_string()),
            GrimpError::CacheVersionMismatch(_) => {
                exceptions::CacheVersionMismatch::new_err(value.to_string())
            }
            GrimpError::FileNotFound(_) => PyFileNotFoundError::new_err(value.to_string()),
            // Not UnicodeDecodeError, as that can't be created from just a message.
            GrimpError::UndecodableFile(_) => PyUnicodeError::new_err(value.to_string()),
        }
    }
}
