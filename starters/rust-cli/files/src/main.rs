use std::process::ExitCode;

const PROJECT_NAME: &str = __PROJECT_NAME_JSON__;

fn main() -> ExitCode {
    let args: Vec<String> = std::env::args().skip(1).collect();
    match args.as_slice() {
        [] => println!("{}", factory_app::greet("developer")),
        [flag] if flag == "--help" => {
            println!("{}\nUsage: factory-app [--name NAME]", PROJECT_NAME)
        }
        [flag, name] if flag == "--name" => println!("{}", factory_app::greet(name)),
        _ => {
            eprintln!("Usage: factory-app [--name NAME]");
            return ExitCode::from(2);
        }
    }
    ExitCode::SUCCESS
}
