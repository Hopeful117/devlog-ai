package com.hopeful117.devlogai.provisioning;

import com.hopeful117.devlogai.authorization.ProjectMembership;
import com.hopeful117.devlogai.authorization.CoreProjectAuthorizationService;
import com.hopeful117.devlogai.authorization.ProjectMembershipRepository;
import com.hopeful117.devlogai.authorization.ProjectOwnershipGrantRecorder;
import com.hopeful117.devlogai.authorization.McpDelegationGrantRepository;
import com.hopeful117.devlogai.config.JpaConfig;
import com.hopeful117.devlogai.project.entity.Project;
import com.hopeful117.devlogai.project.mapper.ProjectMapperImpl;
import com.hopeful117.devlogai.project.repository.ProjectRepository;
import com.hopeful117.devlogai.project.service.ProjectService;
import com.hopeful117.devlogai.project.service.ProjectServiceImpl;
import com.hopeful117.devlogai.projectadministration.ProjectAdministrationService;
import com.hopeful117.devlogai.shared.service.SlugServiceImpl;
import jakarta.persistence.EntityManagerFactory;
import org.hibernate.boot.model.naming.PhysicalNamingStrategySnakeCaseImpl;
import org.postgresql.ds.PGSimpleDataSource;
import org.springframework.context.annotation.AnnotationConfigApplicationContext;
import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.ComponentScan;
import org.springframework.context.annotation.FilterType;
import org.springframework.context.annotation.Import;
import org.springframework.data.jpa.repository.config.EnableJpaRepositories;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.orm.jpa.JpaTransactionManager;
import org.springframework.orm.jpa.LocalContainerEntityManagerFactoryBean;
import org.springframework.orm.jpa.SharedEntityManagerCreator;
import org.springframework.orm.jpa.persistenceunit.PersistenceManagedTypes;
import org.springframework.orm.jpa.vendor.HibernateJpaVendorAdapter;
import org.springframework.transaction.annotation.EnableTransactionManagement;

import javax.sql.DataSource;
import java.util.Map;

// Explicitly registered by the command only. No component scan, Boot auto-configuration,
// web server, scheduling, application events or Flyway execution in this context.
@EnableJpaRepositories(
        basePackageClasses = {ProjectRepository.class, ProjectMembershipRepository.class},
        excludeFilters = @ComponentScan.Filter(
                type = FilterType.ASSIGNABLE_TYPE, classes = McpDelegationGrantRepository.class))
@EnableTransactionManagement
@Import({JpaConfig.class, ProjectServiceImpl.class, ProjectMapperImpl.class, SlugServiceImpl.class,
        ProjectOwnershipGrantRecorder.class, CoreProjectAuthorizationService.class})
class FirstProjectConfiguration {
    static AnnotationConfigApplicationContext open(Map<String, String> env) {
        PGSimpleDataSource dataSource = new PGSimpleDataSource();
        dataSource.setUrl(required(env, "DB_URL"));
        dataSource.setUser(required(env, "DB_USERNAME"));
        dataSource.setPassword(required(env, "DB_PASSWORD"));
        dataSource.setConnectTimeout(5);
        dataSource.setSocketTimeout(25);
        return open(dataSource);
    }

    static AnnotationConfigApplicationContext open(DataSource dataSource) {
        var context = new AnnotationConfigApplicationContext();
        try {
            context.registerBean(DataSource.class, () -> dataSource);
            context.register(FirstProjectConfiguration.class);
            context.refresh();
            return context;
        } catch (RuntimeException exception) {
            context.close();
            throw exception;
        }
    }

    @Bean
    LocalContainerEntityManagerFactoryBean entityManagerFactory(DataSource dataSource) {
        var factory = new LocalContainerEntityManagerFactoryBean();
        factory.setDataSource(dataSource);
        factory.setJpaVendorAdapter(new HibernateJpaVendorAdapter());
        factory.setManagedTypes(PersistenceManagedTypes.of(Project.class.getName(), ProjectMembership.class.getName()));
        // Match Core's persisted column names without enabling Boot's application configuration.
        factory.setJpaPropertyMap(Map.of(
                "hibernate.physical_naming_strategy", PhysicalNamingStrategySnakeCaseImpl.class.getName(),
                "hibernate.hbm2ddl.auto", "validate"));
        return factory;
    }

    @Bean
    JdbcTemplate jdbcTemplate(DataSource dataSource) {
        return new JdbcTemplate(dataSource);
    }

    /** Required by the project service, but never used here: this context only creates a project. */
    @Bean
    ProjectAdministrationService projectAdministrationService(JdbcTemplate jdbcTemplate) {
        return new ProjectAdministrationService(jdbcTemplate, ".");
    }

    @Bean
    JpaTransactionManager transactionManager(EntityManagerFactory factory) {
        return new JpaTransactionManager(factory);
    }

    @Bean
    FirstProjectProvisioning firstProjectProvisioning(
            DataSource dataSource,
            EntityManagerFactory factory,
            ProjectService projects,
            ProjectOwnershipGrantRecorder ownershipGrants) {
        return new FirstProjectProvisioning(new JdbcTemplate(dataSource),
                SharedEntityManagerCreator.createSharedEntityManager(factory), projects, ownershipGrants);
    }

    private static String required(Map<String, String> env, String name) {
        String value = env.get(name);
        if (value == null || value.isBlank()) {
            throw new FirstProjectProvisioning.Blocked("Missing Core database configuration: " + name + ".");
        }
        return value;
    }
}
