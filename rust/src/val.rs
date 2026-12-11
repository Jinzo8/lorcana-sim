//! A Python-like value, for the parsed ability data exported from Python (data/abilities.json): effect tuples,
//! target specs (dicts), conditions. The generic ability engine reads them the way generic.py reads the tuples.

use serde_json::Value;

use crate::custom::{self, Native};

#[derive(Clone, Debug)]
pub enum Val {
    None,
    Bool(bool),
    Int(i64),
    Float(f64),
    Str(&'static str),
    List(Vec<Val>),
    Dict(Vec<(&'static str, Val)>),
    /// a Python callable, ported to Rust (custom/*.rs); `None` until it is ported
    Fn(&'static str, Option<Native>),
    /// custom_kit.T(text): run these parsed effects
    Run(Box<Val>),
}

pub static NONE: Val = Val::None;

fn leak(s: &str) -> &'static str {
    crate::state::intern(s)
}

impl Val {
    pub fn from_json(v: &Value) -> Val {
        match v {
            Value::Null => Val::None,
            Value::Bool(b) => Val::Bool(*b),
            Value::Number(n) => match n.as_i64() {
                Some(i) => Val::Int(i),
                None => Val::Float(n.as_f64().unwrap()),
            },
            Value::String(s) => Val::Str(leak(s)),
            Value::Array(a) => Val::List(a.iter().map(Val::from_json).collect()),
            Value::Object(o) => {
                if let Some(Value::String(k)) = o.get("$fn") {
                    let key = leak(k);
                    return Val::Fn(key, custom::lookup(key));
                }
                if let Some(r) = o.get("$run") {
                    return Val::Run(Box::new(Val::from_json(r)));
                }
                Val::Dict(o.iter().map(|(k, v)| (leak(k), Val::from_json(v))).collect())
            }
        }
    }

    /// e[i] (None past the end, so callers can test `len(e) > i` with is_none)
    #[inline]
    pub fn at(&self, i: usize) -> &Val {
        match self {
            Val::List(v) => v.get(i).unwrap_or(&NONE),
            _ => &NONE,
        }
    }
    #[inline]
    pub fn len(&self) -> usize {
        match self {
            Val::List(v) => v.len(),
            Val::Dict(v) => v.len(),
            _ => 0,
        }
    }
    pub fn list(&self) -> &[Val] {
        match self {
            Val::List(v) => v,
            _ => &[],
        }
    }
    /// spec.get(k): None if missing
    #[inline]
    pub fn get(&self, k: &str) -> &Val {
        match self {
            Val::Dict(v) => v.iter().find(|x| x.0 == k).map(|x| &x.1).unwrap_or(&NONE),
            _ => &NONE,
        }
    }
    #[inline]
    pub fn has(&self, k: &str) -> bool {
        matches!(self, Val::Dict(v) if v.iter().any(|x| x.0 == k))
    }
    #[inline]
    pub fn is_none(&self) -> bool {
        matches!(self, Val::None)
    }
    /// Python truthiness
    pub fn truthy(&self) -> bool {
        match self {
            Val::None => false,
            Val::Bool(b) => *b,
            Val::Int(i) => *i != 0,
            Val::Float(f) => *f != 0.0,
            Val::Str(s) => !s.is_empty(),
            Val::List(v) => !v.is_empty(),
            Val::Dict(v) => !v.is_empty(),
            Val::Fn(..) | Val::Run(_) => true,
        }
    }
    #[inline]
    pub fn str(&self) -> &'static str {
        match self {
            Val::Str(s) => s,
            _ => "",
        }
    }
    pub fn opt_str(&self) -> Option<&'static str> {
        match self {
            Val::Str(s) => Some(s),
            _ => None,
        }
    }
    #[inline]
    pub fn int(&self) -> i32 {
        match self {
            Val::Int(i) => *i as i32,
            Val::Bool(b) => *b as i32,
            Val::Float(f) => *f as i32,
            _ => 0,
        }
    }
    pub fn opt_int(&self) -> Option<i32> {
        match self {
            Val::Int(i) => Some(*i as i32),
            Val::Bool(b) => Some(*b as i32),
            _ => None,
        }
    }
    pub fn is_str(&self, s: &str) -> bool {
        matches!(self, Val::Str(x) if *x == s)
    }
    /// `x in (a, b)` for a list of strings
    pub fn contains_str(&self, s: &str) -> bool {
        self.list().iter().any(|v| v.is_str(s))
    }
    pub fn native(&self) -> &Native {
        match self {
            Val::Fn(_, Some(n)) => n,
            Val::Fn(k, None) => panic!("custom ability function not ported yet: {k}"),
            v => panic!("not a function: {v:?}"),
        }
    }
    pub fn fn_key(&self) -> &'static str {
        match self {
            Val::Fn(k, _) => k,
            _ => "",
        }
    }
}
