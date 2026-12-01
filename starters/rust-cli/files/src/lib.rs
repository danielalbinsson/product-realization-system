pub fn greet(name: &str) -> String {
    let name = name.trim();
    format!(
        "Hello, {}!",
        if name.is_empty() { "developer" } else { name }
    )
}

#[cfg(test)]
mod tests {
    use super::greet;
    #[test]
    fn trims_a_name() {
        assert_eq!(greet("  Ada  "), "Hello, Ada!");
    }
    #[test]
    fn supplies_a_default() {
        assert_eq!(greet(" "), "Hello, developer!");
    }
}
