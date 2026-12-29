package com.hopeful117.devlogai;

import com.hopeful117.devlogai.projectadministration.ProjectAdministrationCommand;
import com.hopeful117.devlogai.provisioning.FirstProjectCommand;
import com.hopeful117.devlogai.provisioning.ProjectOwnerRecoveryCommand;
import com.hopeful117.devlogai.provisioning.ProjectOwnershipAssignmentCommand;
import com.hopeful117.devlogai.provisioning.PersonalOwnerRecoveryCommand;
import com.hopeful117.devlogai.provisioning.PersonalInstallationBaselineCommand;
import org.springframework.boot.SpringApplication;
import org.springframework.boot.autoconfigure.SpringBootApplication;
import org.springframework.boot.context.properties.ConfigurationPropertiesScan;
import org.springframework.context.annotation.Bean;
import org.springframework.scheduling.concurrent.ThreadPoolTaskScheduler;

import java.time.Clock;

@SpringBootApplication
@ConfigurationPropertiesScan
public class DevlogAiBackendApplication {

	@Bean
	Clock clock() {
		return Clock.systemUTC();
	}

	@Bean(name = "aiCredentialRevocationTaskScheduler")
	ThreadPoolTaskScheduler aiCredentialRevocationTaskScheduler() {
		ThreadPoolTaskScheduler scheduler = new ThreadPoolTaskScheduler();
		scheduler.setPoolSize(1);
		scheduler.setThreadNamePrefix("ai-credential-revocation-");
		return scheduler;
	}

	public static void main(String[] args) {
		if (args.length > 0 && FirstProjectCommand.NAME.equals(args[0])) {
			System.exit(FirstProjectCommand.run(args));
		}
		if (args.length > 0 && ProjectOwnerRecoveryCommand.NAME.equals(args[0])) {
			System.exit(ProjectOwnerRecoveryCommand.run(args));
		}
		if (args.length > 0 && ProjectOwnershipAssignmentCommand.NAME.equals(args[0])) {
			System.exit(ProjectOwnershipAssignmentCommand.run(args));
		}
		if (args.length > 0 && PersonalOwnerRecoveryCommand.NAME.equals(args[0])) {
			System.exit(PersonalOwnerRecoveryCommand.run(args));
		}
		if (args.length > 0 && PersonalInstallationBaselineCommand.NAME.equals(args[0])) {
			System.exit(PersonalInstallationBaselineCommand.run(args));
		}
		if (args.length > 0 && ProjectAdministrationCommand.NAME.equals(args[0])) {
			System.exit(ProjectAdministrationCommand.run(args));
		}
		SpringApplication.run(DevlogAiBackendApplication.class, args);
	}

}
