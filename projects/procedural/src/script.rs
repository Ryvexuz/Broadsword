//! One expression per face. No loops, no paths, no calls.

#[derive(Clone, Debug, PartialEq, Eq)]
pub enum ScriptError {
    Syntax,
    Fuel,
    Unknown,
    Forbidden,
}

pub fn eval_material(script: &str, floor: i64) -> Result<String, ScriptError> {
    if script.len() > 200 || script.chars().any(|c| c == '\r' || c == '\\' || c == '/') {
        return Err(ScriptError::Forbidden);
    }
    if script.contains("..") {
        return Err(ScriptError::Forbidden);
    }
    let script = script.trim();
    let rest = script.strip_prefix("material = ").ok_or(ScriptError::Syntax)?;
    let mut fuel = 32u32;
    let value = expr(rest.trim(), floor, &mut fuel)?;
    if !value.chars().all(|c| c.is_ascii_alphanumeric() || c == '_') {
        return Err(ScriptError::Unknown);
    }
    Ok(value)
}

fn expr(text: &str, floor: i64, fuel: &mut u32) -> Result<String, ScriptError> {
    *fuel = fuel.checked_sub(1).ok_or(ScriptError::Fuel)?;
    let text = text.trim();
    if let Some(rest) = text.strip_prefix("if ") {
        let (cond, tail) = rest.split_once(" then ").ok_or(ScriptError::Syntax)?;
        let (yes, no) = tail.split_once(" else ").ok_or(ScriptError::Syntax)?;
        let take_yes = cond_is_true(cond.trim(), floor)?;
        return expr(if take_yes { yes } else { no }, floor, fuel);
    }
    if text == "floor" {
        return Ok(floor.to_string());
    }
    if text.chars().all(|c| c.is_ascii_alphanumeric() || c == '_') && !text.is_empty() {
        return Ok(text.to_string());
    }
    Err(ScriptError::Syntax)
}

fn cond_is_true(cond: &str, floor: i64) -> Result<bool, ScriptError> {
    let (left, right) = cond.split_once(" == ").ok_or(ScriptError::Syntax)?;
    let l = if left.trim() == "floor" {
        floor
    } else {
        left.trim().parse().map_err(|_| ScriptError::Syntax)?
    };
    let r = if right.trim() == "floor" {
        floor
    } else {
        right.trim().parse().map_err(|_| ScriptError::Syntax)?
    };
    Ok(l == r)
}
