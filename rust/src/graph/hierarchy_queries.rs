use crate::errors::{GrimpError, GrimpResult};
use crate::graph::{
    ExtendWithDescendants, Graph, MODULE_NAMES, Module, ModuleIterator, ModuleToken,
};
use crate::module_expressions::ModuleExpression;
use rustc_hash::FxHashSet;

impl Graph {
    pub fn get_module_by_name(&self, name: &str) -> Option<&Module> {
        let interner = MODULE_NAMES.read().unwrap();
        let name = interner.get(name)?;
        match self.modules_by_name.get_by_left(&name) {
            Some(token) => self.get_module(*token),
            None => None,
        }
    }

    pub fn get_module(&self, module: ModuleToken) -> Option<&Module> {
        self.modules.get(module)
    }

    // TODO(peter) Guarantee order?
    pub fn all_modules(&self) -> impl ModuleIterator<'_> {
        self.modules.values()
    }

    pub fn get_module_parent(&self, module: ModuleToken) -> Option<&Module> {
        match self.module_parents.get(module) {
            Some(parent) => parent.map(|parent| self.get_module(parent).unwrap()),
            None => None,
        }
    }

    pub fn get_module_children(&self, module: ModuleToken) -> impl ModuleIterator<'_> {
        let children = match self.module_children.get(module) {
            Some(children) => children
                .iter()
                .map(|child| self.get_module(*child).unwrap())
                .collect(),
            None => Vec::new(),
        };
        children.into_iter()
    }

    /// Return the sets of modules to search between, for an importer and an imported module.
    ///
    /// If `as_packages` is true, each set includes the descendants of the module. In that case, the
    /// sets may have modules in common (i.e. one module is a descendant of the other, or they are
    /// the same module). This is an error unless `ignore_overlap` is true, in which case the shared
    /// modules - which are the whole of the inner package - are removed from the outer package's
    /// set. If the modules are the same, the importer set ends up empty.
    ///
    /// Passing `ignore_overlap` as true when `as_packages` is false is an error.
    pub fn get_importer_and_imported_modules(
        &self,
        importer: ModuleToken,
        imported: ModuleToken,
        as_packages: bool,
        ignore_overlap: bool,
    ) -> GrimpResult<(FxHashSet<ModuleToken>, FxHashSet<ModuleToken>)> {
        if ignore_overlap && !as_packages {
            return Err(GrimpError::IgnoreOverlapWithoutPackages);
        }
        let mut importers = FxHashSet::from_iter([importer]);
        let mut importeds = FxHashSet::from_iter([imported]);
        if as_packages {
            importers.extend_with_descendants(self);
            importeds.extend_with_descendants(self);

            let shared: FxHashSet<_> = importers.intersection(&importeds).cloned().collect();
            if !shared.is_empty() {
                // The shared modules are the whole of the inner package, which is the smaller set.
                let (inner, outer) = if importers.len() >= importeds.len() {
                    (imported, &mut importers)
                } else {
                    (importer, &mut importeds)
                };
                if !ignore_overlap {
                    let inner_name = self.get_module(inner).unwrap().name();
                    return Err(GrimpError::ModulesOverlapSuggestIgnoreOverlap(inner_name));
                }
                outer.retain(|module| !shared.contains(module));
            }
        }
        Ok((importers, importeds))
    }

    /// Returns an iterator over the passed modules descendants.
    ///
    /// Parent modules will be yielded before their child modules.
    pub fn get_module_descendants(&self, module: ModuleToken) -> impl ModuleIterator<'_> {
        let mut descendants = self.get_module_children(module).collect::<Vec<_>>();
        for child in descendants.clone() {
            descendants.extend(self.get_module_descendants(child.token).collect::<Vec<_>>())
        }
        descendants.into_iter()
    }

    pub fn find_matching_modules(
        &self,
        expression: &ModuleExpression,
    ) -> impl ModuleIterator<'_> + use<'_> {
        let modules: FxHashSet<_> = if expression.as_ref().contains('*') {
            let interner = MODULE_NAMES.read().unwrap();
            self.modules
                .values()
                .filter(|m| expression.is_match(interner.resolve(m.interned_name).unwrap()))
                .collect()
        } else {
            // Without wildcards the expression can only match the module with that name,
            // so there's no need to check every module.
            self.get_module_by_name(expression.as_ref())
                .into_iter()
                .collect()
        };
        modules.into_iter()
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::graph::ModuleIterator;
    use derive_new::new;
    use parameterized::parameterized;

    #[derive(Debug, new)]
    struct FindMatchingModulesTestCase<'a> {
        expression: &'a str,
        #[new(into)]
        expected_matching_modules: Vec<&'a str>,
    }

    #[parameterized(case = {
        FindMatchingModulesTestCase::new("foo", ["foo"]),
        FindMatchingModulesTestCase::new("foo.bar.baz", ["foo.bar.baz"]),
        FindMatchingModulesTestCase::new("foo.missing", Vec::<&str>::new()),
        FindMatchingModulesTestCase::new("foo.*", ["foo.bar"]),
        FindMatchingModulesTestCase::new("foo.**", ["foo.bar", "foo.bar.baz"]),
    })]
    fn test_find_matching_modules(case: FindMatchingModulesTestCase) {
        // The test here is just a sense check - we don't need to check again here how all the
        // different types of module expressions work since that is already tested
        // thoroughly elsewhere.
        let mut graph = Graph::default();
        graph.get_or_add_module("foo");
        graph.get_or_add_module("foo.bar");
        graph.get_or_add_module("foo.bar.baz");

        let expression = case.expression.parse().unwrap();

        let matching_modules: FxHashSet<_> =
            graph.find_matching_modules(&expression).tokens().collect();

        assert_eq!(
            matching_modules,
            case.expected_matching_modules
                .into_iter()
                .map(|module| graph.get_module_by_name(module).unwrap().token)
                .collect()
        );
    }
}
